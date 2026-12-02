"""Pliki Commodore 64 w podglądzie F3 (od 1.3).

- PRG z programem w BASIC-u: listing jak po LIST (detokenizacja BASIC V2, kody sterujące w cudzysłowach
  jako {clr}, {red} itd. – tak samo jak petcat z VICE). Kod maszynowy za BASIC-iem (np. „10 SYS2061”)
  i programy w samym kodzie maszynowym: adres ładowania i zrzut szesnastkowy.
- SEQ/USR: tekst PETSCII.
- Obrazy dyskietek .d64/.d71/.d81: katalog jak po LOAD"$",8 i LIST (nazwa, ID, bloki, BLOCKS FREE).
- Format PC64 (.p00/.s00): nagłówek „C64File” jest pomijany.

Tryb znaków jak w C64: „duże litery i grafika” (domyślny po włączeniu komputera) albo „małe i duże litery”
(Shift+C= na C64). Znaki graficzne PETSCII zamieniamy na najbliższe znaki Unicode (ramki, bloki, karty).
"""
import struct
from pathlib import Path

C64_EXT = {".prg", ".seq", ".usr", ".p00", ".s00", ".u00", ".d64", ".d71", ".d81"}
LIMIT = 1024 * 1024

TOKENS = [
    "END", "FOR", "NEXT", "DATA", "INPUT#", "INPUT", "DIM", "READ", "LET", "GOTO", "RUN", "IF", "RESTORE",
    "GOSUB", "RETURN", "REM", "STOP", "ON", "WAIT", "LOAD", "SAVE", "VERIFY", "DEF", "POKE", "PRINT#", "PRINT",
    "CONT", "LIST", "CLR", "CMD", "SYS", "OPEN", "CLOSE", "GET", "NEW", "TAB(", "TO", "FN", "SPC(", "THEN",
    "NOT", "STEP", "+", "-", "*", "/", "↑", "AND", "OR", ">", "=", "<", "SGN", "INT", "ABS", "USR", "FRE",
    "POS", "SQR", "RND", "LOG", "EXP", "COS", "SIN", "TAN", "ATN", "PEEK", "LEN", "STR$", "VAL", "ASC",
    "CHR$", "LEFT$", "RIGHT$", "MID$", "GO",
]
assert len(TOKENS) == 0xCC - 0x80

CONTROL = {
    0x03: "stop", 0x05: "wht", 0x07: "bell", 0x08: "dish", 0x09: "ensh", 0x0A: "lf", 0x0D: "return",
    0x0E: "swlc", 0x11: "down", 0x12: "rvon", 0x13: "home", 0x14: "del", 0x1C: "red", 0x1D: "rght",
    0x1E: "grn", 0x1F: "blu", 0x81: "orng", 0x85: "f1", 0x86: "f3", 0x87: "f5", 0x88: "f7", 0x89: "f2",
    0x8A: "f4", 0x8B: "f6", 0x8C: "f8", 0x8D: "sret", 0x8E: "swuc", 0x90: "blk", 0x91: "up", 0x92: "rvof",
    0x93: "clr", 0x94: "inst", 0x95: "brn", 0x96: "lred", 0x97: "gry1", 0x98: "gry2", 0x99: "lgrn",
    0x9A: "lblu", 0x9B: "gry3", 0x9C: "pur", 0x9D: "left", 0x9E: "yel", 0x9F: "cyn",
}

# Znaki graficzne $A0–$BF (w obu trybach prawie takie same)
_GFX_A0 = " ▌▄▔▁▏▒▕▒◤▕├▗└┐▂┌┴┬┤▎▍▕▔▔▃✓▖▝┘▘▚"
# $C0–$DF w trybie „duże litery i grafika”
_GFX_C0 = "─♠│────││╮╰╯└╲╱┌┐●─♥│╭╳○♣│♦┼▒│π◥"
# $C0–$DF w trybie „małe i duże litery”: duże litery + kilka znaków graficznych
_LOW_C0 = "─ABCDEFGHIJKLMNOPQRSTUVWXYZ┼▒│▒▧"


def petscii_char(c, lower=False):
    """Jeden bajt PETSCII jako znak Unicode (None dla kodów sterujących)."""
    if c == 0x5C:
        return "£"
    if c == 0x5E:
        return "↑"
    if c == 0x5F:
        return "←"
    if 0x20 <= c <= 0x40 or 0x5B <= c <= 0x5D:
        return chr(c)
    if 0x41 <= c <= 0x5A:
        return chr(c + 0x20) if lower else chr(c)
    if 0x60 <= c <= 0x7F:
        c += 0x60                                      # $60–$7F = $C0–$DF
    elif c == 0xFF:
        return "π" if not lower else "▒"
    elif 0xE0 <= c <= 0xFE:
        c -= 0x40                                      # $E0–$FE = $A0–$BE
    if 0xA0 <= c <= 0xBF:
        return _GFX_A0[c - 0xA0]
    if 0xC0 <= c <= 0xDF:
        return (_LOW_C0 if lower else _GFX_C0)[c - 0xC0]
    return None


def petscii_text(data, lower=False, controls=True):
    """Tekst PETSCII (plik SEQ). Kody sterujące jako {nazwa}, RETURN = nowa linia."""
    out = []
    for c in data:
        if c == 0x0D or c == 0x8D:
            out.append("\n")
            continue
        ch = petscii_char(c, lower)
        if ch is not None:
            out.append(ch)
        elif controls:
            out.append("{%s}" % CONTROL.get(c, f"${c:02x}"))
    return "".join(out)


def _in_quotes(c, lower):
    ch = petscii_char(c, lower)
    if ch is not None:
        return ch
    return "{%s}" % CONTROL.get(c, f"${c:02x}")


def basic_lines(data, load):
    """[(numer linii, bajty linii)] z programu BASIC-a albo None, gdy to nie wygląda na BASIC.
    Zwraca też przesunięcie końca programu (za podwójnym zerem)."""
    lines, pos, addr = [], 0, load
    seen = 0
    while pos + 2 <= len(data):
        link = data[pos] | data[pos + 1] << 8
        if link == 0:
            return lines, pos + 2
        if pos + 4 > len(data) or link <= addr or link - load > len(data) + 2:
            return (lines, pos) if lines else (None, 0)
        num = data[pos + 2] | data[pos + 3] << 8
        end = data.find(b"\0", pos + 4)
        if end < 0 or end + 1 != link - load:
            return (lines, pos) if lines else (None, 0)
        lines.append((num, data[pos + 4:end]))
        pos = end + 1
        addr = load + pos
        seen += 1
        if seen > 20000:
            break
    return (lines, pos) if lines else (None, 0)


def detokenize(body, lower=False):
    out, quote = [], False
    for c in body:
        if c == 0x22:
            quote = not quote
            out.append('"')
        elif quote:
            out.append(_in_quotes(c, lower))
        elif 0x80 <= c < 0xCC:
            out.append(TOKENS[c - 0x80])
        elif c == 0xFF:
            out.append("π")
        else:
            ch = petscii_char(c, lower)
            out.append(ch if ch is not None else "{%s}" % CONTROL.get(c, f"${c:02x}"))
    return "".join(out)


def hexdump(data, addr, limit=4096):
    out = []
    for i in range(0, min(len(data), limit), 8):
        chunk = data[i:i + 8]
        hx = " ".join(f"{b:02x}" for b in chunk)
        txt = "".join(petscii_char(b) or "." for b in chunk)
        out.append(f"${addr + i:04x}  {hx:<23}  {txt}")
    if len(data) > limit:
        out.append(f"… (pokazano {limit} z {len(data)} bajtów)")
    return "\n".join(out)


def _strip_pc64(data, ext):
    if ext in (".p00", ".s00", ".u00") and data[:8] == b"C64File\0" and len(data) >= 26:
        return data[26:]
    return data


def prg_listing(data, lower=False):
    """(opis, tekst) dla pliku PRG."""
    if len(data) < 2:
        return "Pusty plik PRG", ""
    load = data[0] | data[1] << 8
    body = data[2:]
    lines, end = basic_lines(body, load) if load in (0x0801, 0x0401, 0x1001, 0x1C01, 0x4001, 0x7001) else (None, 0)
    if not lines:
        return (f"Kod maszynowy · ładowany pod ${load:04x}–${load + len(body) - 1:04x} · {len(body)} B · "
                f"uruchomienie: SYS{load}", hexdump(body, load))
    text = "\n".join(f"{num} {detokenize(b, lower)}" for num, b in lines)
    rest = body[end:]
    desc = f"Program w BASIC-u · {len(lines)} linii · ładowany pod ${load:04x}"
    if len(rest) > 2:
        start = load + end
        text += f"\n\n; --- za programem BASIC: {len(rest)} B kodu maszynowego od ${start:04x} ({start}) ---\n"
        text += hexdump(rest, start, 1024)
        desc += f" + {len(rest)} B kodu maszynowego"
    return desc, text


# ---------------------------------------------------------------- katalog dyskietki
def _free_blocks(img):
    k, d = img.kind, img.d
    free = 0
    if k == "d81":
        for t_s in ((40, 1), (40, 2)):
            b = img.sector(*t_s)
            first = 1 if t_s[1] == 1 else 41
            for i in range(40):
                if first + i != 40:
                    free += b[0x10 + 6 * i]
        return free
    b = img.sector(18, 0)
    for t in range(1, 36):
        if t != 18:
            free += b[4 * t]
    if k == "d71":
        for t in range(36, 71):
            if t != 53:
                free += b[0xDD + t - 36]
    return free


def disk_listing(path, lower=False):
    from .retro import ImageError, _cbm_open, _CBM_TYPES
    img = _cbm_open(path)
    if img.kind == "d81":
        hdr = img.sector(40, 0)
        name, ident = hdr[0x04:0x14], hdr[0x16:0x1B]
    else:
        hdr = img.sector(18, 0)
        name, ident = hdr[0x90:0xA0], hdr[0xA2:0xA7]
    pet = lambda raw: "".join(petscii_char(c, lower) or " " for c in raw)
    lines = [f'0 "{pet(name)}" {pet(ident)}']
    t, s = img.dir_ts
    seen, count = set(), 0
    while t and (t, s) not in seen and len(seen) < 200:
        seen.add((t, s))
        b = img.sector(t, s)
        for i in range(8):
            e = b[i * 32:(i + 1) * 32]
            ftype = e[2]
            if ftype == 0:
                continue
            kind = _CBM_TYPES.get(ftype & 0x07, "???").upper()
            raw = e[5:21]
            end = raw.find(b"\xa0")
            nm, pad = (raw, b"") if end < 0 else (raw[:end], raw[end:])
            blocks = e[30] | e[31] << 8
            star = " " if ftype & 0x80 else "*"
            lock = "<" if ftype & 0x40 else " "
            fname = '"' + "".join(petscii_char(c, lower) or "?" for c in nm) + '"'
            lines.append(f"{blocks:<4} {fname:<18}{star}{kind}{lock}")
            count += 1
        t, s = b[0], b[1]
    try:
        free = _free_blocks(img)
        lines.append(f"{free} BLOCKS FREE.")
    except ImageError:
        pass
    return f"Dyskietka {img.kind.upper()} · plików: {count}", "\n".join(lines)


def describe(path, lower=False):
    """(opis, tekst) dla pliku C64 albo None, gdy plik nie jest plikiem C64."""
    ext = Path(path).suffix.lower()
    if ext not in C64_EXT:
        return None
    if ext in (".d64", ".d71", ".d81"):
        return disk_listing(path, lower)
    with open(path, "rb") as f:
        data = f.read(LIMIT)
    data = _strip_pc64(data, ext)
    if ext in (".prg", ".p00"):
        return prg_listing(data, lower)
    return f"Plik tekstowy PETSCII ({ext[1:].upper()}) · {len(data)} B", petscii_text(data, lower)
