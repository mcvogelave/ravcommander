"""Taśmy C64 (wersja 1.9): PRG → dźwięk dla prawdziwego magnetofonu i z powrotem.

Format taśmy w ROM-ie C64 (standardowy LOAD/SAVE, bez turbo):
  * impuls = jeden pełny okres fali; magnetofon C2N/1530 podaje C64 opadające zbocza,
    C64 mierzy czas między nimi. Trzy długości: krótki S, średni M, długi L
    (w pliku .tap wartości 0x30, 0x42, 0x56 = liczba cykli zegara / 8, zegar PAL 985 248 Hz),
  * bit 0 = S M, bit 1 = M S, początek bajtu = L M, potem 8 bitów (od najmłodszego) i bit kontrolny
    (nieparzysta liczba jedynek), koniec bloku = L S,
  * każdy blok jest zapisany dwa razy: najpierw z odliczaniem $89 $88 … $81, potem kopia z $09 … $01;
    na końcu bajt kontrolny = XOR wszystkich bajtów danych,
  * przed nagłówkiem prowadzący ton 0x6A00 krótkich impulsów (ok. 10 s), przed danymi 0x1A00,
    między kopiami 79 krótkich, po kopii 78 krótkich,
  * nagłówek ma 192 bajty: typ (1 = program BASIC, 3 = program pod stały adres), adres początku i końca,
    nazwa (16 znaków PETSCII, dopełniona spacjami), reszta spacje.

Ten moduł:
  * `prg_to_pulses` / `pulses_to_tap` / `pulses_to_wav` – zapis (kilka programów po kolei na jedną taśmę),
  * `tap_pulses`, `wav_pulses` – impulsy z pliku .tap albo z nagrania WAV (zbocza z histerezą),
  * `decode` – pliki z taśmy (tylko standard ROM; gry z turbo dają „bloki nieznane”),
  * `t64_files` – archiwum .t64,
  * `is_c64_tap`, `list_entries`, `extract` – taśmy .tap/.t64 jak foldery (wpięte w retro2.py).
Wszystko w czystym Pythonie, bez GUI. Okna są w `tapedialog.py`.
"""
import math
import os
import struct
import wave
from pathlib import Path

PAL = 985248
NTSC = 1022727
SHORT, MEDIUM, LONG = 0x30, 0x42, 0x56          # wartości TAP (cykle / 8)
TAP_MAGIC = b"C64-TAPE-RAW"


# ============================================================================ zapis
def _byte_pulses(b):
    out = [LONG, MEDIUM]
    ones = 0
    for i in range(8):
        bit = (b >> i) & 1
        ones += bit
        out += [MEDIUM, SHORT] if bit else [SHORT, MEDIUM]
    check = 1 ^ (ones & 1)
    out += [MEDIUM, SHORT] if check else [SHORT, MEDIUM]
    return out


def _block_pulses(data, leader):
    """Jeden blok z kopią: prowadzący ton, $89…$81 + dane + XOR, przerwa, $09…$01 + dane + XOR, ogon."""
    chk = 0
    for b in data:
        chk ^= b
    out = [SHORT] * leader
    for copy, start in ((0, 0x89), (1, 0x09)):
        for k in range(9):
            out += _byte_pulses(start - k)
        for b in data:
            out += _byte_pulses(b)
        out += _byte_pulses(chk)
        out += [LONG, SHORT]                    # koniec danych
        out += [SHORT] * (79 if copy == 0 else 78)
    return out


def petscii_name(name):
    """Nazwa pliku na taśmie: duże litery ASCII = PETSCII, max 16 znaków."""
    out = bytearray()
    for ch in name.upper():
        c = ord(ch)
        if 0x20 <= c <= 0x5F:
            out.append(c)
        elif ch in "ĄĆĘŁŃÓŚŹŻ":
            out.append(ord("ACELNOSZZ"["ĄĆĘŁŃÓŚŹŻ".index(ch)]))
        else:
            out.append(0x2E)
        if len(out) == 16:
            break
    return bytes(out).ljust(16, b" ")


def header_block(name, start, end, kind=None):
    if kind is None:
        kind = 1 if start == 0x0801 else 3          # program BASIC przenośny, reszta pod stały adres
    h = bytes([kind]) + struct.pack("<HH", start, end) + petscii_name(name)
    return h.ljust(192, b" ")


def prg_to_pulses(programs):
    """programs: [(nazwa, bajty_prg)] → lista impulsów (wartości TAP) i lista pauz [(indeks, sekundy)]."""
    pulses, pauses = [], []
    for k, (name, prg) in enumerate(programs):
        if len(prg) < 3:
            raise ValueError(f"„{name}” jest za krótki na plik PRG")
        start = prg[0] | prg[1] << 8
        body = prg[2:]
        end = start + len(body)
        if end > 0x10000:
            raise ValueError(f"„{name}” nie mieści się w pamięci C64 (adres ${start:04X}, {len(body)} B)")
        if k:
            pauses.append((len(pulses), 2.0))        # przerwa między programami
        pulses += _block_pulses(header_block(name, start, end & 0xFFFF), 0x6A00)
        pauses.append((len(pulses), 0.3))            # silnik zatrzymuje się po nagłówku
        pulses += _block_pulses(body, 0x1A00)
    return pulses, pauses


def pulses_to_tap(pulses, pauses=(), clock=PAL):
    """Plik .tap w wersji 1 (pauzy jako 0 + 24-bitowa liczba cykli)."""
    pause_at = dict(pauses)
    body = bytearray()
    for i, p in enumerate(pulses):
        if i in pause_at:
            cyc = int(pause_at[i] * clock)
            while cyc > 0:
                n = min(cyc, 0xFFFFFF)
                body += b"\0" + struct.pack("<I", n)[:3]
                cyc -= n
        if p < 256:
            body.append(p)
        else:
            body += b"\0" + struct.pack("<I", p * 8)[:3]
    return TAP_MAGIC + bytes([1, 0, 0, 0]) + struct.pack("<I", len(body)) + bytes(body)


def pulses_to_wav(path, pulses, pauses=(), rate=44100, invert=False, sine=False, clock=PAL,
                  volume=0.9, cancel=None, progress=None):
    """Zapis WAV (8 bit, mono). Każdy impuls = jeden okres: najpierw góra, potem dół
    (opadające zbocze wypada na końcu połówki – tam C64 mierzy). invert odwraca fazę."""
    pause_at = dict(pauses)
    amp = int(127 * volume)
    hi, lo = (128 - amp, 128 + amp) if invert else (128 + amp, 128 - amp)
    silence = bytes([128])
    out = bytearray(silence * int(rate * 0.5))
    pos = 0.0                                          # dokładny czas w próbkach (bez dryfu)
    written = 0
    total = len(pulses)
    sine_cache = {}
    for i, p in enumerate(pulses):
        if i in pause_at:
            n = int(pause_at[i] * rate)
            out += silence * n
            pos += n
            written += n
        if cancel and i % 20000 == 0:
            if cancel():
                raise InterruptedError
            if progress:
                progress(int(90 * i / max(1, total)), "")
        dur = p * 8 * rate / clock
        pos += dur
        n = int(round(pos)) - written
        if n < 2:
            n = 2
        written += n
        if sine:
            wave_ = sine_cache.get(n)
            if wave_ is None:
                sign = -1 if invert else 1
                wave_ = bytes(max(0, min(255, int(round(128 + sign * amp * math.sin(2 * math.pi * (k + 0.5) / n)))))
                              for k in range(n))
                sine_cache[n] = wave_
            out += wave_
        else:
            h = n // 2
            out += bytes([hi]) * h + bytes([lo]) * (n - h)
    out += silence * int(rate * 1.0)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(bytes(out))
    return len(out) / rate


def tap_to_wav(tap_path, wav_path, **kw):
    """Gotowy .tap (także z turbo) → WAV. Pauzy z pliku zostają pauzami."""
    pulses, pauses = [], []
    for v in tap_pulses(Path(tap_path).read_bytes(), keep_pauses=True):
        if isinstance(v, float):
            pauses.append((len(pulses), v))
        else:
            pulses.append(v)
    return pulses_to_wav(wav_path, pulses, pauses, **kw)


# ============================================================================ odczyt impulsów
def is_c64_tap(path):
    try:
        with open(path, "rb") as f:
            return f.read(12) in (TAP_MAGIC, b"C16-TAPE-RAW")
    except OSError:
        return False


def tap_pulses(data, keep_pauses=False, clock=PAL):
    """Wartości impulsów (cykle / 8) z pliku .tap. Pauzy: z keep_pauses jako float (sekundy), inaczej pomijane
    (dla dekodera pauza = przerwa w strumieniu, oznaczamy ją wartością 0)."""
    if data[:12] not in (TAP_MAGIC, b"C16-TAPE-RAW"):
        raise ValueError("to nie jest plik .tap z C64")
    ver = data[12]
    size = struct.unpack_from("<I", data, 16)[0]
    body = data[20:20 + size] if size else data[20:]
    out = []
    i = 0
    n = len(body)
    while i < n:
        b = body[i]
        i += 1
        if b:
            out.append(b)
            continue
        if ver >= 1 and i + 3 <= n:
            cyc = body[i] | body[i + 1] << 8 | body[i + 2] << 16
            i += 3
        else:
            cyc = 256 * 8
        if cyc < 2040:                                  # długi impuls zapisany w 3 bajtach
            out.append(max(1, cyc // 8))
        elif keep_pauses:
            out.append(cyc / clock)
        else:
            out.append(0)
    return out


def _read_wav(path):
    """Próbki jednego kanału jako lista int (wyśrodkowane w okolicy 0) + częstotliwość."""
    with wave.open(str(path), "rb") as w:
        ch, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(frames)
    step = ch * width
    if width == 1:
        samples = [b - 128 for b in raw[0::step]]
    elif width == 2:
        import array
        a = array.array("h")
        a.frombytes(raw[:len(raw) // 2 * 2])
        if os.sys.byteorder == "big":
            a.byteswap()
        samples = list(a[0::ch])
    else:
        samples = [int.from_bytes(raw[k + width - 2:k + width], "little", signed=True)
                   for k in range(0, len(raw) - step + 1, step)]
    return samples, rate


def wav_pulses(path, invert=False, clock=PAL, samples=None, rate=None):
    """Impulsy z nagrania: czas między kolejnymi opadającymi (z invert: rosnącymi) zboczami.
    Histereza 8% szczytu, żeby szum przy ciszy nie robił fałszywych impulsów."""
    if samples is None:
        samples, rate = _read_wav(path)
    if not samples:
        return []
    # składowa stała: średnia z próbek (co 7., wystarczy)
    sub = samples[::7] or samples
    mean = sum(sub) / len(sub)
    peak = max(abs(max(sub) - mean), abs(min(sub) - mean)) or 1
    h = peak * 0.08
    scale = rate / clock * 8                          # próbki na jednostkę TAP
    out = []
    state = 0                                         # 1 = góra, -1 = dół
    last = None
    up, down = mean + h, mean - h
    for k, s in enumerate(samples):
        if invert:
            s = 2 * mean - s
        if state <= 0:
            if s > up:
                state = 1
        elif s < down:                                # opadające zbocze
            if last is not None:
                v = (k - last) / scale
                out.append(int(round(v)) if v < 2000 else 0)
            last = k
            state = -1
    return out


# ============================================================================ dekodowanie
def _pilot(pulses):
    """Najczęstszy impuls w zakresie 0x20–0x40 = krótki impuls tonu prowadzącego."""
    hist = {}
    for p in pulses:
        if 0x18 <= p <= 0x45:
            hist[p] = hist.get(p, 0) + 1
    if not hist:
        return SHORT
    best = max(hist, key=hist.get)
    # średnia ważona wokół szczytu (dokładniejsza niż sam szczyt)
    num = den = 0
    for p in range(best - 2, best + 3):
        num += p * hist.get(p, 0)
        den += hist.get(p, 0)
    return num / den


def _symbols(pulses):
    s = _pilot(pulses)
    sm, ml, top = s * 1.19, s * 1.58, s * 2.3
    out = []
    for p in pulses:
        if p <= 0 or p < s * 0.55 or p > top:
            out.append("x")
        elif p < sm:
            out.append("S")
        elif p < ml:
            out.append("M")
        else:
            out.append("L")
    return "".join(out)


def raw_blocks(pulses):
    """Bloki bajtów między znacznikami: [(bajty, błędy_parzystości)]."""
    sym = _symbols(pulses)
    n = len(sym)
    blocks = []
    i = 0
    while True:
        i = sym.find("LM", i)
        if i < 0 or i + 20 > n:
            break
        cur, bad = bytearray(), 0
        while i + 20 <= n and sym[i:i + 2] == "LM":
            val, ones, ok = 0, 0, True
            for b in range(9):
                pair = sym[i + 2 + 2 * b:i + 4 + 2 * b]
                if pair == "SM":
                    bit = 0
                elif pair == "MS":
                    bit = 1
                else:
                    ok = False
                    break
                if b < 8:
                    val |= bit << b
                ones += bit
            if not ok:
                break
            if ones % 2 == 0:
                bad += 1
            cur.append(val)
            i += 20
        if len(cur) >= 10:
            blocks.append((bytes(cur), bad))
        if sym[i:i + 2] == "LS":
            i += 2
        else:
            i += 1
    return blocks


def _records(blocks):
    """Bloki ROM: (dane, czy_dobre). Kopia zastępuje pierwszy zapis, gdy ten był uszkodzony."""
    recs = []
    pending = None
    for data, bad in blocks:
        cd = data[:9]
        if cd == bytes(range(0x89, 0x80, -1)):
            first = True
        elif cd == bytes(range(0x09, 0x00, -1)):
            first = False
        else:
            if pending:
                recs.append(pending)
                pending = None
            recs.append((None, False, data))        # blok spoza standardu
            continue
        payload, chk = data[9:-1], data[-1]
        x = 0
        for b in payload:
            x ^= b
        good = x == chk and bad == 0
        if first:
            if pending:
                recs.append(pending)
            pending = (payload, good, None)
        else:
            if pending is not None:
                if not pending[1] and (good or len(payload) == len(pending[0])):
                    pending = (payload, good, None)
                recs.append(pending)
                pending = None
            else:
                recs.append((payload, good, None))
    if pending:
        recs.append(pending)
    return recs


def _name(raw):
    from .retro import _clean, _petscii
    return _clean(_petscii(raw.rstrip(b" \xa0")))


def decode(pulses):
    """Pliki z taśmy: [{name, kind, start, data (PRG z adresem), ok, note}]."""
    out = []
    recs = _records(raw_blocks(pulses))
    i = 0
    unknown = 0
    while i < len(recs):
        payload, good, raw = recs[i]
        i += 1
        if payload is None or len(payload) < 21:
            unknown += 1
            out.append(dict(name=f"blok_{unknown:02d}", kind="bin", start=0,
                            data=raw if raw is not None else payload, ok=False,
                            note="blok spoza standardu ROM (turbo?)"))
            continue
        kind = payload[0]
        if len(payload) == 192 and kind in (1, 3):
            start, end = struct.unpack_from("<HH", payload, 1)
            name = _name(payload[5:21]) or "bez_nazwy"
            if i < len(recs) and recs[i][0] is not None and not (len(recs[i][0]) == 192 and recs[i][0][0] in (1, 2, 3, 4, 5)):
                body, ok2, _ = recs[i]
                i += 1
                want = (end - start) & 0xFFFF
                note = "" if ok2 else "błąd sumy kontrolnej – plik może być uszkodzony"
                if want and len(body) != want:
                    note = (note + "; " if note else "") + f"długość {len(body)} B zamiast {want} B"
                out.append(dict(name=name, kind="prg", start=start, data=struct.pack("<H", start) + body,
                                ok=good and ok2, note=note))
            else:
                out.append(dict(name=name, kind="prg", start=start, data=b"", ok=False,
                                note="jest nagłówek, brak danych"))
        elif len(payload) == 192 and kind == 4:            # plik SEQ: nagłówek + bloki typu 2
            name = _name(payload[5:21]) or "bez_nazwy"
            body = bytearray()
            ok = good
            while i < len(recs) and recs[i][0] is not None and len(recs[i][0]) == 192 and recs[i][0][0] == 2:
                body += recs[i][0][1:]
                ok = ok and recs[i][1]
                i += 1
            out.append(dict(name=name, kind="seq", start=0, data=bytes(body).rstrip(b"\0"), ok=ok, note=""))
        elif len(payload) == 192 and kind == 5:
            continue                                       # znacznik końca taśmy
        else:
            unknown += 1
            out.append(dict(name=f"blok_{unknown:02d}", kind="bin", start=0, data=payload, ok=good, note=""))
    return out


def decode_wav(path, invert=None):
    """Nagranie → (impulsy, pliki). invert=None: próbujemy obu faz i bierzemy lepszą."""
    samples, rate = _read_wav(path)
    tries = [False, True] if invert is None else [invert]
    best = None
    for inv in tries:
        p = wav_pulses(path, inv, samples=samples, rate=rate)
        files = decode(p)
        score = sum(len(f["data"]) for f in files if f["ok"]) * 4 + sum(len(f["data"]) for f in files)
        if best is None or score > best[0]:
            best = (score, p, files, inv)
    return best[1], best[2], best[3]


# ============================================================================ T64
def t64_files(path):
    """[(nazwa, dane PRG)] z archiwum .t64. Adres końca w wielu plikach jest błędny – liczymy z przesunięć."""
    data = Path(path).read_bytes()
    if not (data[:3] == b"C64" or data[:8].upper().startswith(b"C64S")):
        raise ValueError("to nie jest plik .t64")
    maxe, used = struct.unpack_from("<HH", data, 0x22)
    ents = []
    for k in range(max(maxe, used, 1)):
        o = 0x40 + 32 * k
        if o + 32 > len(data):
            break
        etype, ftype, start, end = data[o], data[o + 1], *struct.unpack_from("<HH", data, o + 2)
        off = struct.unpack_from("<I", data, o + 8)[0]
        if etype == 0 or off >= len(data):
            continue
        ents.append((off, start, end, data[o + 16:o + 32], ftype))
    offs = sorted({e[0] for e in ents}) + [len(data)]
    out = []
    from .retro import _unique
    used_names = set()
    for off, start, end, raw, ftype in ents:
        nxt = offs[offs.index(off) + 1]
        size = (end - start) & 0xFFFF
        if not size or off + size > len(data) or size > nxt - off:
            size = nxt - off
        name = _name(raw) or "bez_nazwy"
        ext = "seq" if (ftype & 7) == 1 else "prg"
        out.append((_unique(f"{name}.{ext}", used_names), struct.pack("<H", start) + data[off:off + size]))
    return out


# ============================================================================ jak folder
def _tap_files(path):
    from .retro import _unique
    files = decode(tap_pulses(Path(path).read_bytes()))
    used, out = set(), []
    for f in files:
        if not f["data"]:
            continue
        suffix = " (uszkodzony)" if not f["ok"] and f["kind"] != "bin" else ""
        out.append((_unique(f"{f['name']}{suffix}.{f['kind']}", used), f["data"]))
    return out


def files_of(path):
    return t64_files(path) if Path(path).suffix.lower() == ".t64" else _tap_files(path)


def list_entries(path):
    mt = os.path.getmtime(path)
    return [(n, False, len(d), mt) for n, d in files_of(path)]


def extract(path, rels, dest, progress, cancel):
    files = dict(files_of(path))
    want = [r.rstrip("/") for r in rels]
    todo = [n for n in files if n in want] or (list(files) if "" in want else [])
    for k, n in enumerate(todo):
        if cancel():
            raise InterruptedError
        progress(int(100 * k / max(1, len(todo))), n)
        with open(os.path.join(dest, n), "wb") as o:
            o.write(files[n])
