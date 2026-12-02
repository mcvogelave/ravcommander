"""Obrazy dysków starych komputerów jako foldery (od 1.2): C64 (.d64, .d71, .d81) i Amiga
(.adf, .hdf z systemem plików OFS/FFS, od 1.3 także PFS3 i SFS; dyski z RDB – każda partycja to osobny folder).

Czysty Python, tylko do odczytu. archive.py używa dwóch funkcji:
  list_entries(obraz)                      -> [(ścieżka, czy_folder, rozmiar, mtime)]
  extract(obraz, ścieżki, cel, progress, cancel)

Pliki C64 dostają rozszerzenie typu („gra.prg”, „notatki.seq”), żeby dało się je otworzyć emulatorem
albo edytorem. Nazwy z PETSCII zamieniamy na zwykłe znaki, „/” na „_”.
PFS3 (1.3): układ bloków wg pfs3aio (blocks.h / pfs3disk.h): rootblock w sektorze 2, anody przez bloki indeksów
(albo superindeks w rozszerzeniu rootblocka), katalogi to łańcuch bloków „DB” z wpisami direntry.
SFS (1.3): układ wg AROS rom/filesys/SFS (blockstructure.h, objects.h): rootblock w bloku 0, kontenery obiektów
„OBJC” połączone w listę, dane plików jako zakresy (extents) w drzewie B+ „BNDC”.
Inne systemy plików (np. ext2 z Linuksa na Amidze) dalej są pustym folderem z dopiskiem.
"""
import os
import re
import struct
from pathlib import Path

RETRO_RE = re.compile(r"\.(d64|d71|d81|adf|hdf)$", re.I)


class ImageError(OSError):
    pass


HFS_MACBINARY = False        # 1.4: pliki Maca z zasobami jako jeden plik MacBinary (.bin) – Opcje → Emulatory


def is_retro(path):
    if RETRO_RE.search(str(path)):
        return True
    from . import retro2                      # 1.4: .lzx, .dms, Atari ST, ZX Spectrum, dyski Maca
    return retro2.is_retro2(path)


# ============================================================================ wspólne
def _unique(name, used):
    """W jednym katalogu dwa pliki o tej samej nazwie (C64 na to pozwala) – drugi dostaje „ (2)”."""
    base, n, cand = name, 2, name
    while cand.lower() in used:
        stem, dot, ext = base.rpartition(".")
        cand = f"{stem} ({n}).{ext}" if dot and stem else f"{base} ({n})"
        n += 1
    used.add(cand.lower())
    return cand


def _clean(name):
    name = name.replace("/", "_").replace("\0", "").strip()
    return name if name not in ("", ".", "..") else "_"


# ============================================================================ C64
_D64_SIZES = {174848: 35, 175531: 35, 196608: 40, 197376: 40}
_D71_SIZES = {349696: 70, 351062: 70}
_D81_SIZES = {819200: 80, 822400: 80}
_CBM_TYPES = {0: "del", 1: "seq", 2: "prg", 3: "usr", 4: "rel"}


def _petscii(raw):
    out = []
    for c in raw:
        if c == 0xA0:                      # dopełnienie nazwy
            break
        if 0x20 <= c <= 0x5B or c == 0x5D:
            out.append(chr(c))
        elif 0xC1 <= c <= 0xDA:
            out.append(chr(c - 0x80))
        elif 0x61 <= c <= 0x7A:
            out.append(chr(c - 0x20))
        elif c == 0x5C:
            out.append("£")
        elif c == 0x5E:
            out.append("↑")
        elif c == 0x5F:
            out.append("←")
        else:
            out.append("_")
    return "".join(out)


class _Cbm:
    def __init__(self, data, kind):
        self.d, self.kind = data, kind
        if kind == "d81":
            self.dir_ts = (40, 3)
        else:
            self.dir_ts = (18, 1)

    def spt(self, t):
        if self.kind == "d81":
            return 40
        if self.kind == "d71" and t > 35:
            t -= 35
        return 21 if t <= 17 else 19 if t <= 24 else 18 if t <= 30 else 17

    def offset(self, t, s):
        if t < 1 or s >= self.spt(t):
            raise ImageError(f"zły sektor {t}/{s}")
        off = 0
        if self.kind == "d71" and t > 35:
            off = 683 * 256
            first = 36
        else:
            first = 1
        for tt in range(first, t):
            off += self.spt(tt) * 256
        return off + s * 256

    def sector(self, t, s):
        o = self.offset(t, s)
        b = self.d[o:o + 256]
        if len(b) < 256:
            raise ImageError(f"sektor {t}/{s} poza obrazem")
        return b

    def chain(self, t, s, cancel=None):
        """Dane pliku: łańcuch sektorów (bajty 0–1 = następny sektor)."""
        out, seen = bytearray(), set()
        while t:
            if (t, s) in seen or len(seen) > 4000:
                break                       # zapętlony łańcuch w uszkodzonym obrazie
            seen.add((t, s))
            if cancel and cancel():
                raise InterruptedError
            b = self.sector(t, s)
            nt, ns = b[0], b[1]
            out += b[2:] if nt else b[2:ns + 1]
            t, s = nt, ns
        return bytes(out)

    def files(self):
        """[(nazwa z rozszerzeniem, typ, (ścieżka, sektor), bloki)]"""
        res, used, seen = [], set(), set()
        t, s = self.dir_ts
        while t and (t, s) not in seen and len(seen) < 200:
            seen.add((t, s))
            b = self.sector(t, s)
            for i in range(8):
                e = b[i * 32:(i + 1) * 32]
                ftype = e[2]
                if ftype == 0:
                    continue                # pusty wpis albo skasowany plik
                kind = _CBM_TYPES.get(ftype & 0x07)
                if kind is None:
                    continue                # partycja CBM (1581) – pomijamy
                name = _clean(_petscii(e[5:21]))
                name = _unique(f"{name}.{kind}", used)
                res.append((name, kind, (e[3], e[4]), e[30] | e[31] << 8))
            t, s = b[0], b[1]
        return res


def _cbm_open(path):
    data = Path(path).read_bytes()
    ext = Path(path).suffix.lower()[1:]
    sizes = {"d64": _D64_SIZES, "d71": _D71_SIZES, "d81": _D81_SIZES}[ext]
    if len(data) not in sizes:
        raise ImageError(f"Nietypowy rozmiar obrazu {ext.upper()}: {len(data)} B")
    return _Cbm(data, ext)


def _cbm_list(path):
    img = _cbm_open(path)
    mtime = os.path.getmtime(path)
    out = []
    for name, kind, (t, s), blocks in img.files():
        try:
            size = len(img.chain(t, s)) if kind != "del" else 0
        except ImageError:
            size = blocks * 254
        out.append((name, False, size, mtime))
    return out


def _cbm_extract(path, rels, dest, progress, cancel):
    img = _cbm_open(path)
    files = img.files()
    want = set(rels)
    for i, (name, kind, (t, s), _b) in enumerate(files):
        if name not in want:
            continue
        progress(int(100 * i / max(1, len(files))), name)
        data = img.chain(t, s, cancel) if kind != "del" else b""
        with open(os.path.join(dest, name), "wb") as f:
            f.write(data)


# ============================================================================ Amiga OFS/FFS
AMIGA_EPOCH = 252460800          # 1978-01-01 w czasie uniksowym
T_HEADER, T_LIST = 2, 16
ST_ROOT, ST_USERDIR, ST_FILE = 1, 2, -3


class _AmigaFS:
    """Jeden wolumin OFS/FFS: offset w pliku obrazu, liczba bloków, rozmiar bloku."""

    def __init__(self, f, start, num_blocks, bsize=512, reserved=2):
        self.f, self.start, self.n, self.bs = f, start, num_blocks, bsize
        boot = self.block(0)
        if boot[:3] != b"DOS":
            raise ImageError("To nie jest system plików AmigaDOS (OFS/FFS)")
        self.ffs = bool(boot[3] & 1)
        self.ht = bsize // 4 - 56                    # rozmiar tablicy haszującej / listy bloków
        self.root = (num_blocks - 1 + reserved) // 2
        r = self.block(self.root)
        if self._l(r, 0) != T_HEADER or self._sl(r, bsize - 4) != ST_ROOT:
            raise ImageError("Nie znaleziono bloku głównego (root)")

    def block(self, n):
        if n < 0 or n >= self.n:
            raise ImageError(f"blok {n} poza woluminem")
        self.f.seek(self.start + n * self.bs)
        b = self.f.read(self.bs)
        if len(b) < self.bs:
            raise ImageError(f"blok {n} poza plikiem obrazu")
        return b

    @staticmethod
    def _l(b, o):
        return struct.unpack_from(">I", b, o)[0]

    @staticmethod
    def _sl(b, o):
        return struct.unpack_from(">i", b, o)[0]

    def name(self, b):
        n = b[self.bs - 80]
        return b[self.bs - 79:self.bs - 79 + min(n, 30)].decode("latin-1")

    def mtime(self, b):
        days, mins, ticks = struct.unpack_from(">iii", b, self.bs - 92)
        return AMIGA_EPOCH + days * 86400 + mins * 60 + ticks / 50

    def entries(self, dir_block):
        """Wpisy katalogu: [(nazwa, numer bloku, blok)] – tablica haszująca + łańcuchy kolizji."""
        b = self.block(dir_block)
        out, seen = [], set()
        for i in range(self.ht):
            n = self._l(b, 24 + 4 * i)
            while n and n not in seen and len(seen) < 100000:
                seen.add(n)
                h = self.block(n)
                out.append((self.name(h), n, h))
                n = self._l(h, self.bs - 16)
        return out

    def walk(self, dir_block=None, prefix=""):
        """Całe drzewo: [(ścieżka, czy_folder, rozmiar, mtime, blok)]."""
        res, used = [], set()
        for name, n, h in self.entries(dir_block or self.root):
            st = self._sl(h, self.bs - 4)
            if st not in (ST_USERDIR, ST_FILE):
                continue                              # dowiązania – pomijamy
            name = _unique(_clean(name), used)
            path = f"{prefix}{name}"
            if st == ST_USERDIR:
                res.append((path, True, 0, self.mtime(h), n))
                res += self.walk(n, path + "/")
            else:
                res.append((path, False, self._l(h, self.bs - 188), self.mtime(h), n))
        return res

    def read_file(self, header, cancel=None):
        h = self.block(header)
        size = self._l(h, self.bs - 188)
        out = bytearray()
        blk, guard = h, 0
        while blk is not None and len(out) < size:
            high = self._l(blk, 8)
            for i in range(min(high, self.ht)):
                if cancel and cancel():
                    raise InterruptedError
                d = self.block(self._l(blk, 24 + 4 * (self.ht - 1 - i)))
                if self.ffs:
                    out += d
                else:                                 # OFS: 24 bajty nagłówka w każdym bloku danych
                    out += d[24:24 + min(self._l(d, 12), self.bs - 24)]
            ext = self._l(blk, self.bs - 8)
            guard += 1
            blk = self.block(ext) if ext and guard < 100000 else None
        return bytes(out[:size])


# ============================================================================ Amiga PFS3
PFS_ROOTBLOCK = 2
PFS_ANODE_ROOTDIR = 5
PFS_SPLIT, PFS_SUPER = 2, 128
PFS_ST_FILE, PFS_ST_DIR, PFS_ST_ROLLOVER = -3, 2, -16


class _PfsFS:
    """Wolumin PFS3 (Professional File System, też PFS2/PDS). Sektory 512 B (albo z DosEnvec),
    bloki „zarezerwowane” (katalogi, anody, indeksy) mają reserved_blksize bajtów."""

    def __init__(self, f, start, nbytes, sec=512):
        self.f, self.start, self.nbytes, self.sec = f, start, nbytes, sec
        r = self.read(PFS_ROOTBLOCK, 1024)
        self.root = r
        if r[:3] not in (b"PFS", b"PDS", b"muP", b"muA", b"AFS"):
            raise ImageError("To nie jest wolumin PFS3")
        self.options = self._l(r, 4)
        self.resbs = struct.unpack_from(">H", r, 64)[0] or 1024
        if self.resbs % sec or self.resbs > 65536:
            raise ImageError(f"dziwny rozmiar bloku PFS3: {self.resbs}")
        self.apb = (self.resbs - 16) // 12           # anod w bloku anod
        self.ipb = (self.resbs - 12) // 4            # wpisów w bloku indeksu
        self.split = bool(self.options & PFS_SPLIT)
        self.super = bool(self.options & PFS_SUPER)
        ext = self._l(r, 88)
        self.ext = self.res(ext) if ext and self.super else None
        self._idx, self._anb = {}, {}

    @staticmethod
    def _l(b, o):
        return struct.unpack_from(">I", b, o)[0]

    def read(self, sector, nbytes):
        off = sector * self.sec
        if off + nbytes > self.nbytes:
            raise ImageError(f"sektor {sector} poza woluminem")
        self.f.seek(self.start + off)
        b = self.f.read(nbytes)
        if len(b) < nbytes:
            raise ImageError(f"sektor {sector} poza plikiem obrazu")
        return b

    def res(self, sector, want=None):
        b = self.read(sector, self.resbs)
        if want and b[:2] != want:
            raise ImageError(f"blok {sector}: oczekiwano {want.decode()}, jest {b[:2]!r}")
        return b

    def index_block(self, nr):
        if nr in self._idx:
            return self._idx[nr]
        if self.super:
            sup, i = divmod(nr, self.ipb)
            if sup > 15 or self.ext is None:
                raise ImageError("superindeks poza zakresem")
            sb = self.res(self._l(self.ext, 64 + 4 * sup), b"SB")
            blk = self._l(sb, 12 + 4 * i)
        else:
            if nr > 98:
                raise ImageError("indeks poza zakresem")
            blk = self._l(self.root, 116 + 4 * nr)
        if not blk:
            raise ImageError(f"brak bloku indeksu {nr}")
        b = self._idx[nr] = self.res(blk, b"IB")
        return b

    def anode(self, nr):
        """(clustersize, blocknr, next)"""
        if self.split:
            seq, off = nr >> 16, nr & 0xFFFF
        else:
            seq, off = divmod(nr, self.apb)
        if off >= self.apb:
            raise ImageError(f"zła anoda {nr}")
        ab = self._anb.get(seq)
        if ab is None:
            idx, i = divmod(seq, self.ipb)
            blk = self._l(self.index_block(idx), 12 + 4 * i)
            if not blk:
                raise ImageError(f"brak bloku anod {seq}")
            ab = self._anb[seq] = self.res(blk, b"AB")
        return struct.unpack_from(">III", ab, 16 + 12 * off)

    def runs(self, nr):
        """Ciągłe obszary danych z łańcucha anod: [(sektor, liczba sektorów)]."""
        out, seen = [], set()
        while nr and nr not in seen and len(seen) < 1000000:
            seen.add(nr)
            size, blk, nxt = self.anode(nr)
            if size:
                out.append((blk, size))
            nr = nxt
        return out

    def entries(self, dir_anode):
        """[(nazwa, typ, anoda, rozmiar, mtime)] – wszystkie bloki „DB” katalogu."""
        out = []
        for blk, n in self.runs(dir_anode):
            for k in range(n):
                b = self.res(blk + k)
                if b[:2] != b"DB":
                    continue
                o = 20
                while o + 18 < self.resbs:
                    nxt = b[o]
                    if nxt == 0 or o + nxt > self.resbs:
                        break
                    typ = struct.unpack_from(">b", b, o + 1)[0]
                    an, size = struct.unpack_from(">II", b, o + 2)
                    day, mins, tick = struct.unpack_from(">HHH", b, o + 10)
                    nl = b[o + 17]
                    name = b[o + 18:o + 18 + nl].decode("latin-1")
                    out.append((name, typ, an, size, AMIGA_EPOCH + day * 86400 + mins * 60 + tick / 50))
                    o += nxt
        return out

    def walk(self, dir_anode=PFS_ANODE_ROOTDIR, prefix="", depth=0):
        res, used = [], set()
        if depth > 64:
            return res
        for name, typ, an, size, mtime in self.entries(dir_anode):
            name = _unique(_clean(name), used)
            path = f"{prefix}{name}"
            if typ == PFS_ST_DIR:
                res.append((path, True, 0, mtime, an))
                res += self.walk(an, path + "/", depth + 1)
            elif typ in (PFS_ST_FILE, PFS_ST_ROLLOVER):
                res.append((path, False, size, mtime, (an, size)))
        return res                                    # dowiązania (3, 4, -4) pomijamy

    def read_file(self, handle, cancel=None):
        an, size = handle
        out = bytearray()
        for blk, n in self.runs(an):
            if cancel and cancel():
                raise InterruptedError
            need = size - len(out)
            if need <= 0:
                break
            out += self.read(blk, min(n * self.sec, need))
        return bytes(out[:size])


# ============================================================================ Amiga SFS
SFS_OTYPE_HIDDEN, SFS_OTYPE_LINK, SFS_OTYPE_DIR = 1, 64, 128


class _SfsFS:
    """Wolumin SFS (Smart File System, SFS\\0). Bloki mają be_blocksize bajtów, numery od początku partycji."""

    def __init__(self, f, start, nbytes):
        self.f, self.start, self.nbytes = f, start, nbytes
        self.bs = 512
        r = self.block(0)
        if r[:3] not in (b"SFS", b"sfs"):
            raise ImageError("To nie jest wolumin SFS")
        self.big = r[:3] == b"SFS"
        bs = self._l(r, 52)
        if bs < 512 or bs & (bs - 1) or bs > 65536:
            raise ImageError(f"dziwny rozmiar bloku SFS: {bs}")
        self.bs = bs
        self.objroot = self._l(r, 104)
        self.extroot = self._l(r, 108)

    def _l(self, b, o):
        return struct.unpack_from(">I", b, o)[0]

    def block(self, n, want=None):
        off = n * self.bs
        if off + self.bs > self.nbytes:
            raise ImageError(f"blok {n} poza woluminem")
        self.f.seek(self.start + off)
        b = self.f.read(self.bs)
        if len(b) < self.bs:
            raise ImageError(f"blok {n} poza plikiem obrazu")
        if want and b[:4] != want:
            raise ImageError(f"blok {n}: oczekiwano {want.decode()}, jest {b[:4]!r}")
        return b

    def objects(self, container):
        """Obiekty z jednego bloku OBJC: [(nazwa, bity, a, b, mtime)] (plik: a=dane, b=rozmiar; katalog: b=pierwszy blok)."""
        b = self.block(container, b"OBJC")
        out, o = [], 24
        end = self.bs - 28
        while o < end and b[o + 25] != 0:
            _uid, _gid, _node, _prot, a, c, date = struct.unpack_from(">HHIIIII", b, o)
            bits = b[o + 24]
            p = b.index(0, o + 25)
            name = b[o + 25:p].decode("latin-1")
            p = b.index(0, p + 1) + 1                 # komentarz
            if p & 1:
                p += 1
            out.append((name, bits, a, c, AMIGA_EPOCH + date))
            o = p
        return out, self._l(b, 16)

    def dir_entries(self, first):
        out, blk, seen = [], first, set()
        while blk and blk not in seen and len(seen) < 100000:
            seen.add(blk)
            objs, blk = self.objects(blk)
            out += objs
        return out

    def walk(self, first=None, prefix="", depth=0):
        if first is None:
            objs, _n = self.objects(self.objroot)
            if not objs:
                return []
            first = objs[0][3]                        # obiekt główny: firstdirblock
        res, used = [], set()
        if depth > 64:
            return res
        for name, bits, a, c, mtime in self.dir_entries(first):
            if bits & (SFS_OTYPE_HIDDEN | SFS_OTYPE_LINK):
                continue                              # kosz „.recycled” i dowiązania
            name = _unique(_clean(name), used)
            path = f"{prefix}{name}"
            if bits & SFS_OTYPE_DIR:
                res.append((path, True, 0, mtime, c))
                if c:
                    res += self.walk(c, path + "/", depth + 1)
            else:
                res.append((path, False, c, mtime, (a, c)))
        return res

    def extent(self, key):
        """Węzeł zakresu z drzewa B+: (bloki, następny blok)."""
        blk, guard = self.extroot, 0
        while guard < 64:
            guard += 1
            b = self.block(blk, b"BNDC")
            count, leaf, nsize = struct.unpack_from(">HBB", b, 12)
            if count == 0 or nsize == 0:
                break
            pick = 0
            for i in range(count - 1, -1, -1):
                if key >= self._l(b, 16 + i * nsize):
                    pick = i
                    break
            o = 16 + pick * nsize
            if leaf:
                k, nxt, _prev, blocks = struct.unpack_from(">IIIH", b, o)
                if k != key:
                    break
                return blocks, nxt
            blk = self._l(b, o + 4)
        raise ImageError(f"brak zakresu dla bloku {key}")

    def read_file(self, handle, cancel=None):
        blk, size = handle
        out, seen = bytearray(), set()
        while blk and len(out) < size and blk not in seen:
            if cancel and cancel():
                raise InterruptedError
            seen.add(blk)
            n, nxt = self.extent(blk)
            need = size - len(out)
            self.f.seek(self.start + blk * self.bs)
            out += self.f.read(min(n * self.bs, need))
            blk = nxt
        return bytes(out[:size])


# ============================================================================ Macintosh HFS
HFS_EPOCH = 2082844800                     # sekundy od 1.01.1904 do 1.01.1970


class _HfsFS:
    """Wolumin Macintosha (HFS, „BD” na +1024) – na dyskach Amigi z emulatorami Maca (Emplant, ShapeShifter,
    Fusion). Czytamy katalog z drzewa B* i dane plików z extentów (też z pliku przepełnienia extentów).
    Plik = gałąź danych; niepusta gałąź zasobów (resource fork) to osobny plik „nazwa.rsrc”."""

    def __init__(self, f, start, nbytes):
        self.f, self.start = f, start
        f.seek(start + 1024)
        m = f.read(162)
        if m[:2] != b"BD":
            raise ImageError("to nie jest wolumin HFS")
        self.al_size = struct.unpack_from(">I", m, 20)[0]
        self.al_start = struct.unpack_from(">H", m, 28)[0] * 512
        if not self.al_size or self.al_size % 512:
            raise ImageError("HFS: zły rozmiar bloku")
        self.name = m[37:37 + min(m[36], 27)].decode("mac_roman", "replace")
        self.overflow = {}
        xt = self._exts(m, 134)
        xt_size = struct.unpack_from(">I", m, 130)[0]
        for _node, recs in self._leaves(xt, xt_size):
            for key, data in recs:
                if len(key) >= 7:
                    fork, fid, sblk = key[0], struct.unpack_from(">I", key, 1)[0], struct.unpack_from(">H", key, 5)[0]
                    self.overflow.setdefault((fork, fid), []).append((sblk, self._exts(data, 0)))
        self.cat = (self._exts(m, 150), struct.unpack_from(">I", m, 146)[0])
        self.children = {}
        for _node, recs in self._leaves(self._fork_exts(self.cat[0], 0, 4), self.cat[1]):
            for key, data in recs:
                if len(key) < 6 or not data:
                    continue
                parent = struct.unpack_from(">I", key, 1)[0]
                name = key[6:6 + key[5]].decode("mac_roman", "replace")
                self.children.setdefault(parent, []).append((name, data))

    @staticmethod
    def _exts(b, o):
        return [struct.unpack_from(">HH", b, o + 4 * i) for i in range(3)]

    def _fork_exts(self, first, fork, fid):
        exts = [e for e in first if e[1]]
        have = sum(n for _s, n in exts)
        for sblk, more in sorted(self.overflow.get((fork, fid), [])):
            if sblk >= have:
                exts += [e for e in more if e[1]]
                have = sum(n for _s, n in exts)
        return exts

    def _read(self, exts, size, cancel=None):
        out = bytearray()
        for blk, n in exts:
            if cancel and cancel():
                raise InterruptedError
            need = size - len(out)
            if need <= 0:
                break
            self.f.seek(self.start + self.al_start + blk * self.al_size)
            out += self.f.read(min(n * self.al_size, need))
        return bytes(out[:size])

    def _leaves(self, exts, size):
        """[(numer węzła, [(klucz bez bajtu długości, dane)])] dla liści drzewa B* zapisanego w extentach."""
        if not size:
            return []
        data = self._read(exts, size)
        ns = 512
        if len(data) < ns:
            return []
        hdr = data[14:14 + 106]
        node = struct.unpack_from(">I", hdr, 10)[0]           # bthFNode = pierwszy liść
        ns = struct.unpack_from(">H", hdr, 18)[0] or 512
        res, seen = [], set()
        while node and node not in seen and (node + 1) * ns <= len(data):
            seen.add(node)
            nd = data[node * ns:(node + 1) * ns]
            flink, _bl, ntype, _h, nrecs = struct.unpack_from(">IIbBH", nd, 0)
            if ntype != -1:                                   # -1 = liść
                break
            recs = []
            for i in range(nrecs):
                o = struct.unpack_from(">H", nd, ns - 2 * (i + 1))[0]
                if o >= ns:
                    continue
                kl = nd[o]
                d = o + 1 + kl
                d += d & 1
                recs.append((nd[o + 1:o + 1 + kl], nd[d:]))
            res.append((node, recs))
            node = flink
        return res

    def walk(self, dir_id=2, prefix="", depth=0):
        res, used = [], set()
        if depth > 64:
            return res
        for name, d in sorted(self.children.get(dir_id, []), key=lambda x: x[0].casefold()):
            typ = d[0]
            if typ == 1 and len(d) >= 18:                       # folder
                did = struct.unpack_from(">I", d, 6)[0]
                mtime = max(0, struct.unpack_from(">I", d, 14)[0] - HFS_EPOCH)
                nm = _unique(_clean(name), used)
                res.append((prefix + nm, True, 0, mtime, did))
                res += self.walk(did, prefix + nm + "/", depth + 1)
            elif typ == 2 and len(d) >= 98:                      # plik
                fid = struct.unpack_from(">I", d, 20)[0]
                dlen = struct.unpack_from(">I", d, 26)[0]
                rlen = struct.unpack_from(">I", d, 36)[0]
                mtime = max(0, struct.unpack_from(">I", d, 48)[0] - HFS_EPOCH)
                dext = self._fork_exts(self._exts(d, 74), 0, fid)
                rext = self._fork_exts(self._exts(d, 86), 0xFF, fid)
                if rlen and HFS_MACBINARY:                       # 1.4: dane + zasoby w jednym pliku
                    from .retro2 import macbinary_size
                    nm = _unique(_clean(name) + ".bin", used)
                    raw_c, raw_m = struct.unpack_from(">II", d, 44)
                    res.append((prefix + nm, False, macbinary_size(dlen, rlen), mtime,
                                ("mb", name, bytes(d[4:20]), raw_c, raw_m, dext, dlen, rext, rlen)))
                    continue
                if dlen or not rlen:
                    nm = _unique(_clean(name), used)
                    res.append((prefix + nm, False, dlen, mtime, (dext, dlen)))
                if rlen:
                    nm = _unique(_clean(name) + ".rsrc", used)
                    res.append((prefix + nm, False, rlen, mtime, (rext, rlen)))
        return res

    def read_file(self, handle, cancel=None):
        if handle[0] == "mb":
            from .retro2 import macbinary
            _mb, name, finfo, ct, mt, dext, dlen, rext, rlen = handle
            return macbinary(name, finfo, ct, mt, self._read(dext, dlen, cancel), self._read(rext, rlen, cancel))
        exts, size = handle
        return self._read(exts, size, cancel)


def _rdb_partitions(f, size):
    """Partycje z Rigid Disk Block: [(nazwa, offset, bloki, rozmiar bloku, zarezerwowane, dostype)]."""
    for blk in range(16):
        f.seek(blk * 512)
        b = f.read(512)
        if b[:4] == b"RDSK":
            break
    else:
        return None
    bb = struct.unpack_from(">I", b, 16)[0] or 512
    part = struct.unpack_from(">I", b, 28)[0]
    out, seen = [], set()
    while part not in (0, 0xFFFFFFFF) and part not in seen and len(seen) < 64:
        seen.add(part)
        f.seek(part * bb)
        p = f.read(bb)
        if p[:4] != b"PART":
            break
        nlen = p[36]
        name = p[37:37 + min(nlen, 31)].decode("latin-1") or f"DH{len(out)}"
        env = struct.unpack_from(">17I", p, 128)
        size_block, surfaces, spb, bpt, reserved = env[1], env[3], env[4], env[5], env[6]
        low, high, dostype = env[9], env[10], env[16]
        sec = size_block * 4 or 512
        cyl = surfaces * bpt
        start = low * cyl * sec
        blocks_sec = (high - low + 1) * cyl
        fs_bs = sec * max(1, spb)
        out.append((_clean(name), start, blocks_sec * sec // fs_bs, fs_bs, reserved or 2, dostype, sec))
        part = struct.unpack_from(">I", p, 16)[0]
    return out


def _dostype_name(t):
    raw = struct.pack(">I", t)
    tag = raw[:3].decode("latin-1", "replace")
    return f"{tag}{raw[3]}" if raw[3] < 10 else raw.decode("latin-1", "replace")


def _open_volume(f, start, nbytes, sec, fs_bs, reserved, dostype=None):
    """Rozpoznaje system plików po pierwszych bajtach woluminu (albo po DosType z RDB)."""
    f.seek(start)
    head = f.read(4)
    tag = head[:3]
    if dostype is not None and (dostype >> 8) in (0x504653, 0x504453, 0x6D7550):   # PFS / PDS / muP(FS)
        tag = b"PFS"
    elif dostype is not None and (dostype >> 8) in (0x534653, 0x736673):          # SFS / sfs
        tag = b"SFS"
    if tag in (b"PFS", b"PDS", b"muP", b"muA", b"AFS"):
        return _PfsFS(f, start, nbytes, sec)
    if tag in (b"SFS", b"sfs"):
        return _SfsFS(f, start, nbytes)
    if tag[:3] not in (b"DOS", b"PFS", b"SFS"):
        f.seek(start + 1024)
        if f.read(2) == b"BD":                       # wolumin Maca (HFS) – np. partycja emulatora Emplant
            return _HfsFS(f, start, nbytes)
    return _AmigaFS(f, start, nbytes // fs_bs, fs_bs, reserved)


def _amiga_volumes(f, path):
    """[(folder, wolumin albo None, opis błędu)] – ADF/hardfile: jeden wolumin bez folderu."""
    size = os.path.getsize(path)
    parts = _rdb_partitions(f, size) if path.lower().endswith(".hdf") else None
    if parts is None:
        return [("", _open_volume(f, 0, size, 512, 512, 2), None)]
    vols = []
    for name, start, blocks, bs, reserved, dostype, sec in parts:
        known = (dostype >> 8) in (0x444F53, 0x504653, 0x504453, 0x6D7550, 0x534653, 0x736673)
        if not known:
            vols.append((f"{name} ({_dostype_name(dostype)} – nieobsługiwany)", None, "fs"))
            continue
        try:
            vols.append((name, _open_volume(f, start, blocks * bs, sec, bs, reserved, dostype), None))
        except ImageError as e:
            vols.append((f"{name} (błąd: {e})", None, str(e)))
    return vols


def _amiga_list(path):
    out = []
    with open(path, "rb") as f:
        for folder, fs, _err in _amiga_volumes(f, path):
            pre = folder + "/" if folder else ""
            if folder:
                out.append((folder, True, 0, os.path.getmtime(path)))
            if fs:
                out += [(pre + p, d, s, m) for p, d, s, m, _n in fs.walk()]
    return out


def _amiga_extract(path, rels, dest, progress, cancel):
    want = [r.rstrip("/") for r in rels]
    with open(path, "rb") as f:
        todo = []
        for folder, fs, _err in _amiga_volumes(f, path):
            pre = folder + "/" if folder else ""
            if folder and any(w == folder for w in want):
                os.makedirs(os.path.join(dest, folder), exist_ok=True)
            if not fs:
                continue
            for p, is_dir, size, mtime, n in fs.walk():
                full = pre + p
                if any(full == w or full.startswith(w + "/") for w in want):
                    todo.append((fs, full, is_dir, size, mtime, n))
        total = sum(t[3] for t in todo) or 1
        done = 0
        for fs, full, is_dir, size, mtime, n in todo:
            if cancel():
                raise InterruptedError
            target = os.path.join(dest, full)
            if is_dir:
                os.makedirs(target, exist_ok=True)
                continue
            progress(int(100 * done / total), Path(full).name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as o:
                o.write(fs.read_file(n, cancel))
            os.utime(target, (mtime, mtime))
            done += size
        for fs, full, is_dir, size, mtime, n in todo:     # daty folderów na końcu
            if is_dir:
                try:
                    os.utime(os.path.join(dest, full), (mtime, mtime))
                except OSError:
                    pass


# ============================================================================ wejście
def list_entries(path):
    if not RETRO_RE.search(path):
        from . import retro2
        return retro2.list_entries(path)
    if re.search(r"\.d(64|71|81)$", path, re.I):
        return _cbm_list(path)
    return _amiga_list(path)


def extract(path, rels, dest, progress, cancel):
    os.makedirs(dest, exist_ok=True)
    try:
        if not RETRO_RE.search(path):
            from . import retro2
            retro2.extract(path, rels, dest, progress, cancel)
        elif re.search(r"\.d(64|71|81)$", path, re.I):
            _cbm_extract(path, rels, dest, progress, cancel)
        else:
            _amiga_extract(path, rels, dest, progress, cancel)
    except InterruptedError:
        from .archive import Canceled
        raise Canceled
    progress(100, "")
