"""Obrazek → grafika C64 (wersja 1.9): PNG/JPG/… na prawdziwego Commodore 64.

Formaty wyjściowe:
  * Koala Painter (.koa, 10 003 B, multicolor 160×200: w każdym polu 4×8 trzy kolory + wspólne tło),
  * Art Studio (.art, 9 009 B, hires 320×200: w każdym polu 8×8 dwa kolory),
  * samouruchamiający się .prg (multicolor albo hires): LOAD, RUN – obrazek na ekranie,
    dowolny klawisz wraca do BASIC-a. Taki plik można od razu zamienić na WAV (tape.py) i nagrać na kasetę.

Kolory dobieramy w każdym polu osobno: najpierw najbliższy kolor palety dla każdego piksela, potem z kilku
najczęstszych kandydatów wybieramy parę (hires) albo trójkę (multicolor) z najmniejszym błędem.
Dithering (Bayer 4×4) dodaje do pikseli regularny szum przed wyborem koloru – łagodniejsze przejścia.
Czysty Python (bez numpy) – obrazek 320×200 liczy się 1–3 s.
"""
import itertools
import struct

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .retroimg import C64_PALETTE

PAL = C64_PALETTE
NAMES = ["czarny", "biały", "czerwony", "błękitny", "fioletowy", "zielony", "niebieski", "żółty",
         "pomarańczowy", "brązowy", "jasnoczerwony", "ciemnoszary", "szary", "jasnozielony", "jasnoniebieski",
         "jasnoszary"]
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
FITS = {"fit": "Dopasuj (z ramką)", "fill": "Wypełnij (przytnij)", "stretch": "Rozciągnij"}


def _dist(a, b):
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return 2 * dr * dr + 4 * dg * dg + 3 * db * db


def prepare(img, multicolor, fit="fit", fill_rgb=(0, 0, 0)):
    """QImage → lista wierszy [(r,g,b)] w rozdzielczości C64 (160×200 albo 320×200)."""
    w, h = (160, 200) if multicolor else (320, 200)
    canvas = QImage(320, 200, QImage.Format_RGB32)
    canvas.fill(QColor(*fill_rgb))
    src = img.convertToFormat(QImage.Format_RGB32)
    if fit == "stretch":
        scaled = src.scaled(320, 200, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    elif fit == "fill":
        scaled = src.scaled(320, 200, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    else:
        scaled = src.scaled(320, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p = QPainter(canvas)
    p.drawImage((320 - scaled.width()) // 2, (200 - scaled.height()) // 2, scaled)
    p.end()
    if multicolor:
        canvas = canvas.scaled(160, 200, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    rows = []
    for y in range(h):
        line = []
        for x in range(w):
            c = canvas.pixel(x, y)
            line.append(((c >> 16) & 255, (c >> 8) & 255, c & 255))
        rows.append(line)
    return rows


def _dither(rows, strength):
    if strength <= 0:
        return rows
    amp = strength * 64 / 16
    out = []
    for y, line in enumerate(rows):
        b = BAYER[y & 3]
        nl = []
        for x, (r, g, bl) in enumerate(line):
            d = (b[x & 3] - 7.5) * amp
            nl.append((r + d, g + d, bl + d))
        out.append(nl)
    return out


def _cell_costs(rows, x0, y0, cw):
    """Dla każdego piksela pola: lista 16 odległości od kolorów palety."""
    return [[_dist(rows[y0 + yy][x0 + xx], c) for c in PAL] for yy in range(8) for xx in range(cw)]


def _candidates(costs, exclude=(), k=6):
    count = [0] * 16
    for d in costs:
        count[min(range(16), key=d.__getitem__)] += 1
    order = sorted((c for c in range(16) if c not in exclude), key=lambda c: (-count[c], c))
    return [c for c in order[:k] if count[c]] or order[:1]


def best_background(rows):
    count = [0] * 16
    for line in rows[::2]:
        for px in line[::2]:
            count[min(range(16), key=lambda c: _dist(px, PAL[c]))] += 1
    return max(range(16), key=count.__getitem__)


def encode(img, multicolor=True, fit="fit", dither=0.0, background=None, progress=None):
    """→ dict(bitmap 8000 B, screen 1000 B, color 1000 B, bg, multicolor)."""
    rows0 = prepare(img, multicolor, fit, PAL[background] if background is not None else (0, 0, 0))
    if multicolor and background is None:
        background = best_background(rows0)
        rows0 = prepare(img, True, fit, PAL[background])
    rows = _dither(rows0, dither)
    bg = background if background is not None else 0
    cw = 4 if multicolor else 8
    bitmap, screen, color = bytearray(8000), bytearray(1000), bytearray(1000)
    for cell in range(1000):
        if progress and cell % 40 == 0 and progress(cell // 10):
            raise InterruptedError
        cx, cy = cell % 40, cell // 40
        costs = _cell_costs(rows, cx * cw, cy * 8, cw)
        if multicolor:
            cand = _candidates(costs, exclude=(bg,))
            while len(cand) < 3:
                cand.append(next(c for c in range(16) if c not in cand and c != bg))
            best = None
            for trio in itertools.combinations(cand, 3):
                sets = (bg,) + trio
                err = sum(min(d[c] for c in sets) for d in costs)
                if best is None or err < best[0]:
                    best = (err, sets)
            sets = best[1]
            screen[cell] = (sets[1] << 4) | sets[2]
            color[cell] = sets[3]
            for line in range(8):
                byte = 0
                for k in range(4):
                    d = costs[line * 4 + k]
                    v = min(range(4), key=lambda i: d[sets[i]])
                    byte |= v << (6 - 2 * k)
                bitmap[cell * 8 + line] = byte
        else:
            cand = _candidates(costs)
            if len(cand) == 1:
                cand.append(0 if cand[0] else 1)
            best = None
            for a, b in itertools.combinations(cand, 2):
                err = sum(min(d[a], d[b]) for d in costs)
                if best is None or err < best[0]:
                    best = (err, a, b)
            _e, fg, bk = best
            screen[cell] = (fg << 4) | bk
            for line in range(8):
                byte = 0
                for k in range(8):
                    d = costs[line * 8 + k]
                    if d[fg] < d[bk]:
                        byte |= 0x80 >> k
                bitmap[cell * 8 + line] = byte
    return dict(bitmap=bytes(bitmap), screen=bytes(screen), color=bytes(color), bg=bg, multicolor=multicolor)


def render(pic, border=None):
    """Zakodowany obrazek → QImage 320×200 (dokładnie to, co pokaże C64)."""
    q = [(0xFF << 24) | (r << 16) | (g << 8) | b for r, g, b in PAL]
    out = QImage(320, 200, QImage.Format_RGB32)
    bm, sc, co = pic["bitmap"], pic["screen"], pic["color"]
    for cell in range(1000):
        cx, cy = (cell % 40) * 8, (cell // 40) * 8
        if pic["multicolor"]:
            opts = (q[pic["bg"]], q[sc[cell] >> 4], q[sc[cell] & 15], q[co[cell] & 15])
            for line in range(8):
                byte = bm[cell * 8 + line]
                for k in range(4):
                    c = opts[(byte >> (6 - 2 * k)) & 3]
                    out.setPixel(cx + 2 * k, cy + line, c)
                    out.setPixel(cx + 2 * k + 1, cy + line, c)
        else:
            fg, bk = q[sc[cell] >> 4], q[sc[cell] & 15]
            for line in range(8):
                byte = bm[cell * 8 + line]
                for k in range(8):
                    out.setPixel(cx + k, cy + line, fg if byte & (0x80 >> k) else bk)
    return out


# ============================================================================ pliki
def koala(pic):
    return b"\x00\x60" + pic["bitmap"] + pic["screen"] + pic["color"] + bytes([pic["bg"]])


def art_studio(pic, border=0):
    """Art Studio hires: $2000, bitmapa, ekran, ramka + 6 bajtów zapasu (9009 B jak w oryginale)."""
    return b"\x00\x20" + pic["bitmap"] + pic["screen"] + bytes([border]) + bytes(6)


def load_art(data):
    """Odczyt Art Studio (9009/9002 B) → dict jak encode()."""
    if len(data) in (9009, 9003, 9002) or (len(data) > 9002 and data[:2] == b"\x00\x20"):
        data = data[2:]
    return dict(bitmap=data[:8000], screen=data[8000:9000], color=bytes(1000), bg=0, multicolor=False)


def _asm_viewer(multicolor, border, bg, scr, col):
    """Kod 6502 przeglądarki od $080D. scr/col = adresy buforów ekranu i koloru."""
    c = bytearray()

    def lda(v):
        c.extend((0xA9, v))

    def sta(a):
        c.extend((0x8D, a & 255, a >> 8))
    lda(border); sta(0xD020)
    lda(bg); sta(0xD021)
    c.extend((0xA2, 0x00))                               # LDX #0
    loop = 0x080D + len(c)
    for k in range(4):
        c.extend((0xBD, (scr + 250 * k) & 255, (scr + 250 * k) >> 8))       # LDA scr+250k,X
        c.extend((0x9D, (0x0400 + 250 * k) & 255, (0x0400 + 250 * k) >> 8))  # STA $0400+250k,X
        c.extend((0xBD, (col + 250 * k) & 255, (col + 250 * k) >> 8))
        c.extend((0x9D, (0xD800 + 250 * k) & 255, (0xD800 + 250 * k) >> 8))
    c.append(0xE8)                                       # INX
    c.extend((0xE0, 250))                                # CPX #250
    off = loop - (0x080D + len(c) + 2)
    c.extend((0xD0, off & 255))                          # BNE loop
    lda(0x3B); sta(0xD011)                               # tryb bitmapy
    lda(0x18 if multicolor else 0x08); sta(0xD016)
    lda(0x18); sta(0xD018)                               # ekran $0400, bitmapa $2000
    wait = 0x080D + len(c)
    c.extend((0x20, 0xE4, 0xFF))                         # JSR GETIN
    off = wait - (0x080D + len(c) + 2)
    c.extend((0xF0, off & 255))                          # BEQ wait
    lda(0x1B); sta(0xD011)                               # powrót do tekstu
    lda(0xC8); sta(0xD016)
    lda(0x15); sta(0xD018)
    lda(0x0E); sta(0xD020)
    lda(0x06); sta(0xD021)
    c.extend((0x20, 0x44, 0xE5))                         # JSR $E544 – czyść ekran
    c.append(0x60)                                       # RTS
    return bytes(c)


def viewer_prg(pic, border=0):
    """Samouruchamiający się program: 10 SYS2061, kod, bufory ekranu/koloru, bitmapa od $2000."""
    stub = bytes([0x0C, 0x08, 0x0A, 0x00, 0x9E]) + b"2061" + bytes([0, 0, 0])   # $0801–$080C
    code_len = len(_asm_viewer(True, 0, 0, 0, 0))
    scr = 0x080D + code_len
    col = scr + 1000
    code = _asm_viewer(pic["multicolor"], border, pic["bg"] if pic["multicolor"] else border, scr, col)
    body = stub + code + pic["screen"] + pic["color"]
    body = body.ljust(0x2000 - 0x0801, b"\0") + pic["bitmap"]
    return struct.pack("<H", 0x0801) + body
