"""Grafika z Amigi i starych programów w podglądzie (od 1.3), w czystym Pythonie:

- IFF ILBM (.iff, .ilbm, .lbm, .brush …): 1–8 bitplanów, ByteRun1, EHB (64 kolory), HAM6 i HAM8,
  maska, 24-bitowe ILBM (deep), PBM z Deluxe Painta (chunky).
- IFF ANIM (.anim): pierwsza klatka + odtwarzanie animacji z kompresją ANIM-5 (Byte Vertical Delta)
  i ANIM-7 (Long/Short Vertical Delta), także z HAM.
- TGA: zapas, gdy Qt nie ma wtyczki TGA (bez kompresji i RLE; 8/16/24/32 bity, paleta, szarości).

Bitplany zamieniamy na piksele na dużych liczbach całkowitych (bajt → 8 bajtów 0/1, przesunięcie o numer
planu i OR całego wiersza naraz) – wystarczająco szybko bez numpy.
"""
import struct
from pathlib import Path

from PySide6.QtGui import QImage

IFF_EXT = {".iff", ".ilbm", ".lbm", ".ilb", ".brush", ".bsh", ".pic", ".anim", ".anm"}
CAMG_HAM, CAMG_EHB = 0x800, 0x80
_EXPAND = [bytes((b >> (7 - i)) & 1 for i in range(8)) for b in range(256)]


class IffError(ValueError):
    pass


# ---------------------------------------------------------------- IFF
def _chunks(data, start, end):
    o = start
    while o + 8 <= end:
        cid = data[o:o + 4]
        size = struct.unpack_from(">I", data, o + 4)[0]
        yield cid, o + 8, min(size, end - o - 8)
        o += 8 + size + (size & 1)


def _byterun1(src, need):
    out = bytearray()
    i, n = 0, len(src)
    while i < n and len(out) < need:
        c = src[i]
        i += 1
        if c < 128:
            out += src[i:i + c + 1]
            i += c + 1
        elif c > 128:
            if i < n:
                out += bytes([src[i]]) * (257 - c)
            i += 1
    if len(out) < need:
        out += bytes(need - len(out))
    return bytes(out[:need])


class Ilbm:
    """Jedna klatka: wymiary, plany (lista bytearray, każdy rowbytes*h), paleta, tryb."""

    def __init__(self):
        self.w = self.h = self.planes = 0
        self.masking = self.compression = 0
        self.cmap = []
        self.camg = 0
        self.rowbytes = 0
        self.bitplanes = []        # [bytearray(rowbytes*h)] dla każdego planu
        self.chunky = None         # PBM: bajty indeksów
        self.deep = None           # 24/32 bity: gotowy QImage

    def copy(self):
        c = Ilbm()
        c.__dict__.update(self.__dict__)
        c.bitplanes = [bytearray(p) for p in self.bitplanes]
        return c


def _parse_ilbm(data, start, end, kind=b"ILBM"):
    img = Ilbm()
    body = None
    for cid, o, size in _chunks(data, start, end):
        if cid == b"BMHD":
            img.w, img.h, _x, _y, img.planes, img.masking, img.compression = struct.unpack_from(">HHhhBBB", data, o)
        elif cid == b"CMAP":
            raw = data[o:o + size]
            img.cmap = [(raw[i], raw[i + 1], raw[i + 2]) for i in range(0, len(raw) - 2, 3)]
        elif cid == b"CAMG":
            img.camg = struct.unpack_from(">I", data, o)[0]
        elif cid == b"BODY":
            body = data[o:o + size]
    if not img.w or not img.h:
        raise IffError("brak nagłówka BMHD")
    if body is None:
        return img, None
    if kind == b"PBM ":                                  # Deluxe Paint PC: piksele po bajcie
        rb = img.w + (img.w & 1)
        raw = _byterun1(body, rb * img.h) if img.compression == 1 else body
        img.chunky = bytes(b"".join(raw[y * rb:y * rb + img.w] for y in range(img.h)))
        return img, body
    img.rowbytes = ((img.w + 15) // 16) * 2
    nplanes = img.planes + (1 if img.masking == 1 else 0)
    need = img.rowbytes * nplanes * img.h
    raw = _byterun1(body, need) if img.compression == 1 else (bytes(body) + bytes(max(0, need - len(body))))
    rb = img.rowbytes
    planes = [bytearray(rb * img.h) for _ in range(img.planes)]
    for y in range(img.h):
        base = y * rb * nplanes
        for p in range(img.planes):
            planes[p][y * rb:(y + 1) * rb] = raw[base + p * rb:base + (p + 1) * rb]
    img.bitplanes = planes
    return img, body


def _palette(img):
    cmap = list(img.cmap)
    n = 1 << min(img.planes, 8)
    if not cmap:
        cmap = [(i * 255 // max(1, n - 1),) * 3 for i in range(n)]
    # palety z 4 bitami na kolor (stare programy) rozciągamy: 0xF0 → 0xFF
    if cmap and all((c & 0x0F) == 0 for rgb in cmap for c in rgb):
        cmap = [tuple(c | (c >> 4) for c in rgb) for rgb in cmap]
    if img.camg & CAMG_EHB and img.planes == 6:
        cmap = (cmap + [(0, 0, 0)] * 32)[:32]
        cmap += [(r // 2, g // 2, b // 2) for r, g, b in cmap]
    return cmap


def _indices(img):
    """Bajty z indeksem koloru każdego piksela (w*h)."""
    if img.chunky is not None:
        return img.chunky
    w, h, rb = img.w, img.h, img.rowbytes
    rows = []
    for y in range(h):
        acc = 0
        for p, plane in enumerate(img.bitplanes[:8]):
            row = plane[y * rb:(y + 1) * rb]
            if not any(row):
                continue
            expanded = b"".join(_EXPAND[b] for b in row)
            acc |= int.from_bytes(expanded, "big") << p
        rows.append(acc.to_bytes(rb * 8, "big")[:w])
    return b"".join(rows)


def to_qimage(img):
    if img.deep is not None:
        return img.deep
    w, h = img.w, img.h
    idx = _indices(img)
    ham = img.camg & CAMG_HAM and img.planes in (6, 8)
    if not ham:
        q = QImage(idx, w, h, w, QImage.Format_Indexed8).copy()
        cmap = _palette(img)
        q.setColorTable([0xFF000000 | (r << 16) | (g << 8) | b for r, g, b in cmap] +
                        [0xFF000000] * (256 - len(cmap)))
        return q
    # HAM: kolor zależy od poprzedniego piksela w wierszu
    cmap = _palette(img)
    bits = 4 if img.planes == 6 else 6
    shift = 8 - bits
    mask = (1 << bits) - 1
    out = bytearray(w * h * 4)
    o = 0
    for y in range(h):
        r, g, b = cmap[0] if cmap else (0, 0, 0)
        row = idx[y * w:(y + 1) * w]
        for v in row:
            ctl = v >> bits
            val = v & mask
            if ctl == 0:
                r, g, b = cmap[val] if val < len(cmap) else (0, 0, 0)
            else:
                c8 = (val << shift) | (val >> (bits - shift) if bits > shift else val)
                if ctl == 1:
                    b = c8 & 255
                elif ctl == 2:
                    r = c8 & 255
                else:
                    g = c8 & 255
            out[o] = b
            out[o + 1] = g
            out[o + 2] = r
            out[o + 3] = 255
            o += 4
    return QImage(bytes(out), w, h, w * 4, QImage.Format_ARGB32).copy()


def _deep_ilbm(img):
    """ILBM z 24 albo 32 planami: każdy kolor osobno po 8 planów."""
    w, h, rb = img.w, img.h, img.rowbytes
    out = bytearray(w * h * 4)
    for y in range(h):
        chans = []
        for c in range(3):
            acc = 0
            for p in range(8):
                plane = img.bitplanes[c * 8 + p]
                row = plane[y * rb:(y + 1) * rb]
                if any(row):
                    acc |= int.from_bytes(b"".join(_EXPAND[x] for x in row), "big") << p
            chans.append(acc.to_bytes(rb * 8, "big")[:w])
        r, g, b = chans
        o = y * w * 4
        out[o:o + w * 4:4] = b
        out[o + 1:o + w * 4:4] = g
        out[o + 2:o + w * 4:4] = r
        out[o + 3:o + w * 4:4] = b"\xff" * w
    return QImage(bytes(out), w, h, w * 4, QImage.Format_ARGB32).copy()


def load_ilbm(data):
    if data[:4] != b"FORM" or data[8:12] not in (b"ILBM", b"PBM "):
        raise IffError("to nie jest obraz IFF ILBM")
    end = min(len(data), 8 + struct.unpack_from(">I", data, 4)[0])
    img, _ = _parse_ilbm(data, 12, end, data[8:12])
    if img.planes >= 24 and img.bitplanes:
        img.deep = _deep_ilbm(img)
    return img


# ---------------------------------------------------------------- ANIM
class Anim:
    """Animacja IFF ANIM: frames() zwraca kolejne (QImage, czas w 1/60 s)."""

    def __init__(self, data):
        if data[:4] != b"FORM" or data[8:12] != b"ANIM":
            raise IffError("to nie jest animacja IFF ANIM")
        self.data = data
        end = min(len(data), 8 + struct.unpack_from(">I", data, 4)[0])
        self.forms = [(o, o + size) for cid, o, size in _chunks(data, 12, end)
                      if cid == b"FORM" and data[o:o + 4] == b"ILBM"]
        if not self.forms:
            raise IffError("animacja bez klatek")
        first, _ = _parse_ilbm(data, self.forms[0][0] + 4, self.forms[0][1])
        if not first.bitplanes:
            raise IffError("pierwsza klatka bez obrazu")
        self.first = first
        self.ops = set()

    def __len__(self):
        return len(self.forms)

    def frames(self):
        """Generator klatek. Podwójny bufor jak na Amidze (delta zwykle do klatki sprzed dwóch)."""
        buf = [self.first.copy(), self.first.copy()]
        yield to_qimage(buf[0]), 6
        cur = 0
        for n, (o, end) in enumerate(self.forms[1:], start=1):
            anhd = dlta = None
            frame_cmap = None
            for cid, co, size in _chunks(self.data, o + 4, end):
                if cid == b"ANHD":
                    anhd = self.data[co:co + size]
                elif cid == b"DLTA":
                    dlta = (co, size)
                elif cid == b"CMAP":
                    raw = self.data[co:co + size]
                    frame_cmap = [(raw[i], raw[i + 1], raw[i + 2]) for i in range(0, len(raw) - 2, 3)]
            if anhd is None or dlta is None:
                continue
            op = anhd[0]
            reltime = struct.unpack_from(">I", anhd, 14)[0] if len(anhd) >= 18 else 6
            interleave = anhd[18] if len(anhd) > 18 else 0
            bits = struct.unpack_from(">I", anhd, 20)[0] if len(anhd) >= 24 else 0
            self.ops.add(op)
            target = (cur + 1) % 2 if interleave in (0, 2) else cur
            img = buf[target]
            if frame_cmap:
                for b in buf:
                    b.cmap = frame_cmap
            if op == 5:
                _anim5(self.data, dlta[0], img)
            elif op == 7:
                _anim7(self.data, dlta[0], img, bool(bits & 1))
            elif op == 0:
                full, _ = _parse_ilbm(self.data, o + 4, end)
                if full.bitplanes:
                    img.bitplanes = full.bitplanes
            else:
                raise IffError(f"kompresja ANIM-{op} nie jest obsługiwana (są ANIM-5 i ANIM-7)")
            cur = target
            yield to_qimage(img), max(1, reltime)


def _anim5(data, base, img):
    rb, h = img.rowbytes, img.h
    for p in range(min(img.planes, 8)):
        ptr = struct.unpack_from(">I", data, base + 4 * p)[0]
        if not ptr:
            continue
        plane = img.bitplanes[p]
        i = base + ptr
        for col in range(rb):
            ops = data[i]
            i += 1
            pos = col
            for _ in range(ops):
                op = data[i]
                i += 1
                if op == 0:                       # ten sam bajt count razy
                    cnt, val = data[i], data[i + 1]
                    i += 2
                    for _r in range(cnt):
                        if pos < rb * h:
                            plane[pos] = val
                        pos += rb
                elif op < 0x80:                   # pomiń wiersze
                    pos += op * rb
                else:                             # różne bajty
                    cnt = op & 0x7F
                    for _r in range(cnt):
                        if pos < rb * h:
                            plane[pos] = data[i]
                        i += 1
                        pos += rb


def _anim7(data, base, img, long_data):
    rb, h = img.rowbytes, img.h
    size = 4 if long_data else 2
    cols = rb // size
    for p in range(min(img.planes, 8)):
        optr = struct.unpack_from(">I", data, base + 4 * p)[0]
        dptr = struct.unpack_from(">I", data, base + 32 + 4 * p)[0]
        if not optr:
            continue
        plane = img.bitplanes[p]
        i, d = base + optr, base + dptr
        for col in range(cols):
            ops = data[i]
            i += 1
            pos = col * size
            for _ in range(ops):
                op = data[i]
                i += 1
                if op == 0:
                    cnt = data[i]
                    i += 1
                    val = data[d:d + size]
                    d += size
                    for _r in range(cnt):
                        if pos + size <= rb * h:
                            plane[pos:pos + size] = val
                        pos += rb
                elif op < 0x80:
                    pos += op * rb
                else:
                    for _r in range(op & 0x7F):
                        if pos + size <= rb * h:
                            plane[pos:pos + size] = data[d:d + size]
                        d += size
                        pos += rb


# ---------------------------------------------------------------- TGA
def load_tga(data):
    if len(data) < 18:
        raise IffError("za krótki plik TGA")
    idlen, cmtype, itype = data[0], data[1], data[2]
    cmfirst, cmlen, cmbits = struct.unpack_from("<HHB", data, 3)
    w, h, bpp, desc = struct.unpack_from("<HHBB", data, 12)
    if itype not in (1, 2, 3, 9, 10, 11) or not w or not h:
        raise IffError("nieobsługiwany rodzaj TGA")
    o = 18 + idlen
    pal = []
    if cmtype == 1:
        eb = (cmbits + 7) // 8
        for k in range(cmlen):
            pal.append(_tga_px(data, o + k * eb, cmbits))
        o += cmlen * eb
    pb = (bpp + 7) // 8
    n = w * h
    if itype >= 9:                               # RLE
        raw = bytearray()
        while len(raw) < n * pb and o < len(data):
            c = data[o]
            o += 1
            cnt = (c & 0x7F) + 1
            if c & 0x80:
                raw += data[o:o + pb] * cnt
                o += pb
            else:
                raw += data[o:o + cnt * pb]
                o += cnt * pb
    else:
        raw = data[o:o + n * pb]
    raw = bytes(raw) + bytes(max(0, n * pb - len(raw)))
    out = bytearray(n * 4)
    base = itype & 7
    for k in range(n):
        if base == 1:
            idx = raw[k * pb] - cmfirst
            b, g, r, a = pal[idx] if 0 <= idx < len(pal) else (0, 0, 0, 255)
        elif base == 3:
            v = raw[k * pb]
            b = g = r = v
            a = 255
        else:
            b, g, r, a = _tga_px(raw, k * pb, bpp)
        out[k * 4:k * 4 + 4] = bytes((b, g, r, a))
    q = QImage(bytes(out), w, h, w * 4, QImage.Format_ARGB32).copy()
    if not desc & 0x20:                          # domyślnie TGA zaczyna od dołu
        q = q.mirrored(False, True)
    if desc & 0x10:
        q = q.mirrored(True, False)
    return q


def _tga_px(d, o, bits):
    if bits in (15, 16):
        v = d[o] | d[o + 1] << 8
        r, g, b = (v >> 10) & 31, (v >> 5) & 31, v & 31
        return (b << 3 | b >> 2, g << 3 | g >> 2, r << 3 | r >> 2, 255)
    if bits == 24:
        return (d[o], d[o + 1], d[o + 2], 255)
    if bits == 32:
        return (d[o], d[o + 1], d[o + 2], d[o + 3])
    return (d[o], d[o], d[o], 255)


# ---------------------------------------------------------------- wejście
def sniff(path):
    """'ilbm', 'anim' albo None – po nagłówku, niezależnie od rozszerzenia."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
    except OSError:
        return None
    if head[:4] == b"FORM":
        if head[8:12] in (b"ILBM", b"PBM "):
            return "ilbm"
        if head[8:12] == b"ANIM":
            return "anim"
    return None


def describe(img):
    mode = "HAM" if img.camg & CAMG_HAM else "EHB" if img.camg & CAMG_EHB and img.planes == 6 else None
    colors = "16 mln kolorów" if img.planes >= 24 else f"{1 << img.planes} kolorów" if not mode else mode
    return f"{img.w}×{img.h} px · {img.planes} bitplanów · {colors}"


# ---------------------------------------------------------------- ikony Amigi .info (1.4)
# Paleta Workbencha 2.x/3.x (4 kolory) rozszerzona do 8 kolorów MagicWB – takie ikony zwykle się widzi.
WB_PALETTE = [(0x95, 0x95, 0x95), (0x00, 0x00, 0x00), (0xFF, 0xFF, 0xFF), (0x3B, 0x67, 0xA2),
              (0x7B, 0x7B, 0x7B), (0xAF, 0xAF, 0xAF), (0xAA, 0x90, 0x7C), (0xFF, 0xA9, 0x97)]
WB13_PALETTE = [(0x00, 0x55, 0xAA), (0xFF, 0xFF, 0xFF), (0x00, 0x00, 0x00), (0xFF, 0x88, 0x00)]
ICON_TYPES = {1: "dysk", 2: "szuflada", 3: "program", 4: "projekt", 5: "kosz", 6: "urządzenie", 7: "Kickstart",
              8: "AppIcon"}


class AmigaIcon:
    def __init__(self):
        self.images = []        # QImage: zwykła, zaznaczona
        self.kind = ""
        self.style = ""         # „klasyczna”, „GlowIcon (OS 3.5)”, „PNG (OS4 / AROS)”
        self.default_tool = ""
        self.tooltypes = []
        self.stack = 0


def _planar_image(data, o, palette):
    """Struktura Image (20 B) + bitplany od `o`. Zwraca (QImage, nowy offset)."""
    if o + 20 > len(data):
        raise IffError("ucięta ikona")
    _l, _t, w, h, depth = struct.unpack_from(">hhHHH", data, o)
    pick, onoff = data[o + 14], data[o + 15]
    o += 20
    if not (0 < w <= 1024 and 0 < h <= 1024 and depth <= 8):
        raise IffError("zły rozmiar obrazka ikony")
    row = ((w + 15) // 16) * 2
    planes = []
    for p in range(depth):
        if pick & (1 << p) or pick == 0:
            planes.append((p, data[o:o + row * h]))
            o += row * h
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(0)
    for y in range(h):
        for x in range(w):
            c = 0
            for p, pl in planes:
                b = pl[y * row + (x >> 3)] if y * row + (x >> 3) < len(pl) else 0
                if b & (0x80 >> (x & 7)):
                    c |= 1 << p
            for p in range(depth):
                if not (pick & (1 << p)) and pick and onoff & (1 << p):
                    c |= 1 << p
            if c:                                       # kolor 0 = tło okna Workbencha → przezroczyste
                r, g, bl = palette[c % len(palette)]
                img.setPixel(x, y, 0xFF000000 | r << 16 | g << 8 | bl)
    return img, o


class _Bits:
    def __init__(self, data):
        self.d, self.pos = data, 0

    def get(self, n):
        v = 0
        for _ in range(n):
            i = self.pos >> 3
            if i >= len(self.d):
                raise IffError("koniec danych")
            v = (v << 1) | ((self.d[i] >> (7 - (self.pos & 7))) & 1)
            self.pos += 1
        return v


def _glow_rle(data, depth, count):
    bits, out = _Bits(data), []
    while len(out) < count:
        n = bits.get(8)
        if n < 128:
            out += [bits.get(depth) for _ in range(n + 1)]
        elif n > 128:
            v = bits.get(depth)
            out += [v] * (257 - n)
    return out[:count]


def _glow_icon(data):
    """GlowIcons (FORM ICON z kawałkami FACE i IMAG)."""
    i = data.find(b"FORM")
    while i >= 0 and data[i + 8:i + 12] != b"ICON":
        i = data.find(b"FORM", i + 4)
    if i < 0:
        return []
    end = min(len(data), i + 8 + struct.unpack_from(">I", data, i + 4)[0])
    w = h = 0
    pal_prev = None
    out = []
    for cid, o, size in _chunks(data, i + 12, end):
        if cid == b"FACE":
            w, h = data[o] + 1, data[o + 1] + 1
        elif cid == b"IMAG" and w:
            transp, ncol, flags, ifmt, pfmt, depth = data[o:o + 6]
            isize, psize = struct.unpack_from(">HH", data, o + 6)
            ncol += 1
            body = data[o + 10:o + size]
            raw = body[:isize + 1]
            pal_raw = body[isize + 1:isize + 1 + psize + 1]
            px = _glow_rle(raw, depth, w * h) if ifmt == 1 else list(raw[:w * h])
            if flags & 2:
                pb = bytes(_glow_rle(pal_raw, 8, ncol * 3)) if pfmt == 1 else pal_raw
                pal_prev = [tuple(pb[k * 3:k * 3 + 3]) for k in range(ncol)]
            pal = pal_prev or WB_PALETTE
            img = QImage(w, h, QImage.Format_ARGB32)
            img.fill(0)
            for k, c in enumerate(px):
                if flags & 1 and c == transp:
                    continue
                if c < len(pal) and len(pal[c]) == 3:
                    r, g, b = pal[c]
                    img.setPixel(k % w, k // w, 0xFF000000 | r << 16 | g << 8 | b)
            out.append(img)
    return out


def _cstr(data, o):
    """Napis AmigaOS w ikonie: długość (4 B, z zerem) + tekst."""
    n = struct.unpack_from(">I", data, o)[0]
    if n > 4096:
        raise IffError("zły napis")
    return data[o + 4:o + 4 + n].split(b"\0")[0].decode("latin-1"), o + 4 + n


def load_icon(data):
    """Ikona .info → AmigaIcon (obrazki jako QImage). Najpierw PNG (OS4/AROS), potem GlowIcons, potem klasyczna."""
    ic = AmigaIcon()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        q = QImage.fromData(data, "PNG")
        if not q.isNull():
            ic.images, ic.style = [q], "PNG (OS4 / AROS)"
        return ic
    if len(data) < 78 or data[:2] != b"\xE3\x10":
        raise IffError("to nie jest ikona Amigi (.info)")
    ic.kind = ICON_TYPES.get(data[48], "?")
    render, select = struct.unpack_from(">II", data, 22)
    drawer = struct.unpack_from(">I", data, 66)[0]
    tool_ptr, types_ptr = struct.unpack_from(">II", data, 50)
    ic.stack = struct.unpack_from(">I", data, 74)[0]
    o = 78 + (56 if drawer else 0)
    classic = []
    pal = WB_PALETTE
    try:
        if render:
            img, o = _planar_image(data, o, pal)
            classic.append(img)
        if select:
            img, o = _planar_image(data, o, pal)
            classic.append(img)
        if tool_ptr:
            ic.default_tool, o = _cstr(data, o)
        if types_ptr:
            n = struct.unpack_from(">I", data, o)[0] // 4 - 1
            o += 4
            for _ in range(max(0, min(n, 200))):
                t, o = _cstr(data, o)
                ic.tooltypes.append(t)
    except (IffError, struct.error, IndexError):
        pass
    glow = []
    try:
        glow = _glow_icon(data)
    except (IffError, struct.error, IndexError):
        glow = []
    p = data.find(b"\x89PNG\r\n\x1a\n")
    if glow:
        ic.images, ic.style = glow, "GlowIcon (OS 3.5)"
    elif p > 0 and not (q := QImage.fromData(data[p:], "PNG")).isNull():
        ic.images, ic.style = [q], "PNG (OS4 / AROS)"
    else:
        ic.images, ic.style = classic, "klasyczna (Workbench)"
    return ic


def icon_thumbnail(path, size=256):
    """Miniatura do listy plików: pierwszy obrazek ikony, powiększony ×2 bez wygładzania (piksele jak na Amidze)."""
    try:
        with open(path, "rb") as f:
            data = f.read(512 * 1024)
        ic = load_icon(data)
    except (OSError, IffError, struct.error, IndexError):
        return QImage()
    if not ic.images:
        return QImage()
    img = ic.images[0]
    from PySide6.QtCore import Qt
    scale = max(1, min(4, size // max(img.width(), img.height(), 1)))
    if scale > 1:
        img = img.scaled(img.width() * scale, img.height() * scale, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    return img


# ---------------------------------------------------------------- C64 Koala Painter (1.7, konwersja hurtem)
C64_PALETTE = [
    (0, 0, 0), (255, 255, 255), (104, 55, 43), (112, 164, 178), (111, 61, 134), (88, 141, 67),
    (53, 40, 121), (184, 199, 111), (111, 79, 37), (67, 57, 0), (154, 103, 89), (68, 68, 68),
    (108, 108, 108), (154, 210, 132), (108, 94, 181), (149, 149, 149),
]
KOALA_EXT = {".koa", ".kla", ".gg"}


def is_koala(path):
    """Koala Painter: 10003 bajty (z adresem ładowania) albo 10001 (bez). Nazwa .koa/.kla albo C64-owe „?pic …”."""
    p = Path(str(path))
    try:
        size = p.stat().st_size
    except OSError:
        return False
    name = p.name.lower()
    return size in (10003, 10001) and (p.suffix.lower() in KOALA_EXT or name.startswith(("pic ", "\x81pic")) or
                                       (len(name) > 4 and name[1:4] == "pic"))


def load_koala(data):
    """Bajty pliku Koala -> QImage 320×200 (multicolor: piksele podwójnej szerokości)."""
    if len(data) >= 10003:
        data = data[2:]
    if len(data) < 10001:
        raise IffError("za krótki plik Koala")
    bitmap, screen, color, bg = data[:8000], data[8000:9000], data[9000:10000], data[10000] & 15
    pal = [(0xFF << 24) | (r << 16) | (g << 8) | b for r, g, b in C64_PALETTE]
    out = bytearray(320 * 200 * 4)
    for cell in range(1000):
        cx, cy = (cell % 40) * 8, (cell // 40) * 8
        opts = (pal[bg], pal[screen[cell] >> 4], pal[screen[cell] & 15], pal[color[cell] & 15])
        for line in range(8):
            byte = bitmap[cell * 8 + line]
            row = (cy + line) * 320 + cx
            for k in range(4):
                c = opts[(byte >> (6 - 2 * k)) & 3].to_bytes(4, "little")
                o = (row + 2 * k) * 4
                out[o:o + 4] = c
                out[o + 4:o + 8] = c
    return QImage(bytes(out), 320, 200, 320 * 4, QImage.Format_ARGB32).copy()


def load_retro_qimage(path):
    """Obraz IFF ILBM/PBM (Amiga) albo Koala (C64) jako QImage; None, gdy to nie jest żaden z nich."""
    if sniff(path) == "ilbm":
        with open(path, "rb") as f:
            return to_qimage(load_ilbm(f.read()))
    if is_koala(path):
        with open(path, "rb") as f:
            return load_koala(f.read())
    return None
