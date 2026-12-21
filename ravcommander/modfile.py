"""Moduły ProTracker / SoundTracker (.mod, „mod.nazwa”) – odczyt nagłówka, sampli i patternów (wersja 1.8).

Budowa pliku MOD (31 sampli):
  0     20 B   tytuł
  20    31×30  sample: nazwa 22 B, długość (słowa), finetune, głośność, początek pętli (słowa), długość pętli (słowa)
  950   1 B    długość utworu (ile pozycji w kolejności)
  951   1 B    restart
  952   128 B  kolejność patternów
  1080  4 B    znacznik: M.K., M!K!, FLT4, 4CHN, 6CHN, 8CHN, xxCH…
  1084  patterny: 64 wiersze × kanały × 4 bajty, potem dane sampli (8 bit ze znakiem)
Stary SoundTracker (15 sampli) nie ma znacznika: nagłówek kończy się na 600 bajcie.

Każda nuta (4 bajty): sssspppp pppppppp sssseeee xxxxxxxx – numer sampla (górne bity z bajtu 0 i 2), okres
(period Amigi, 12 bitów), efekt (4 bity) i jego parametr.
"""
import struct
import wave

NOTES = ["C-", "C#", "D-", "D#", "E-", "F-", "F#", "G-", "G#", "A-", "A#", "B-"]
# okresy ProTrackera (finetune 0) dla oktaw 1–3; w mod-ach z PC bywają też oktawy 0 i 4
PERIODS = [856, 808, 762, 720, 678, 640, 604, 570, 538, 508, 480, 453,
           428, 404, 381, 360, 340, 320, 302, 285, 269, 254, 240, 226,
           214, 202, 190, 180, 170, 160, 151, 143, 135, 127, 120, 113]
PAL_C3 = 8287                                  # Hz: sampel zagrany jako C-2 w ProTrackerze (okres 428, Amiga PAL)


def _s(raw):
    return "".join(c if c.isprintable() else " " for c in raw.split(b"\0", 1)[0].decode("latin-1")).rstrip()


def channels_of(sig):
    if sig in (b"M.K.", b"M!K!", b"FLT4", b"4CHN", b"N.T."):
        return 4
    if sig in (b"FLT8", b"CD81", b"OKTA", b"OCTA"):
        return 8
    if sig[1:4] == b"CHN" and sig[:1].isdigit():
        return int(sig[:1])
    if sig[2:4] in (b"CH", b"CN") and sig[:2].isdigit():
        return int(sig[:2])
    if sig[:3] == b"TDZ" and sig[3:4].isdigit():
        return int(sig[3:4])
    return 0


class Sample:
    def __init__(self, nr, name, length, finetune, volume, loop_start, loop_len):
        self.nr, self.name = nr, name
        self.length, self.finetune, self.volume = length, finetune, volume
        self.loop_start, self.loop_len = loop_start, loop_len
        self.offset = 0                         # w pliku (ustawiane po odczycie patternów)

    @property
    def looped(self):
        return self.loop_len > 2


class Module:
    def __init__(self, data):
        if len(data) < 600:
            raise ValueError("za krótki plik")
        sig = data[1080:1084] if len(data) >= 1084 else b""
        ch = channels_of(sig)
        self.signature = sig.decode("latin-1", "replace") if ch else "(brak – SoundTracker 15 sampli)"
        nsamp = 31 if ch else 15
        self.channels = ch or 4
        self.title = _s(data[:20])
        self.samples = []
        for i in range(nsamp):
            o = 20 + i * 30
            name = _s(data[o:o + 22])
            ln, ft, vol, ls, ll = struct.unpack_from(">HBBHH", data, o + 22)
            ft &= 15
            self.samples.append(Sample(i + 1, name, ln * 2, ft - 16 if ft > 7 else ft, min(vol, 64), ls * 2, ll * 2))
        o = 20 + nsamp * 30
        self.song_length = data[o]
        self.restart = data[o + 1]
        self.order = list(data[o + 2:o + 130])
        if not 1 <= self.song_length <= 128:
            raise ValueError("to nie wygląda na moduł MOD (zła długość utworu)")
        used = self.order[:self.song_length]
        self.patterns = max(self.order) + 1 if ch else max(used) + 1
        self.pat_offset = o + 130 + (4 if ch else 0)
        self.pat_size = 64 * self.channels * 4
        off = self.pat_offset + self.patterns * self.pat_size
        if off > len(data) + 16:
            raise ValueError("plik jest krótszy niż patterny z nagłówka")
        for s in self.samples:
            s.offset = off
            off += s.length
        self.data = data
        self.truncated = off > len(data)        # brakuje końca sampli (często w ripach)

    # ---- patterny
    def row(self, pattern, row):
        base = self.pat_offset + pattern * self.pat_size + row * self.channels * 4
        cells = []
        for c in range(self.channels):
            b = self.data[base + c * 4:base + c * 4 + 4]
            if len(b) < 4:
                cells.append((0, 0, 0, 0))
                continue
            smp = (b[0] & 0xF0) | (b[2] >> 4)
            period = ((b[0] & 0x0F) << 8) | b[1]
            cells.append((period, smp, b[2] & 0x0F, b[3]))
        return cells

    def pattern_text(self, pattern):
        lines = []
        for r in range(64):
            cells = [f"{note_name(p)} {s:02X} {e:X}{x:02X}" if (p or s or e or x) else "--- .. ...."
                     for p, s, e, x in self.row(pattern, r)]
            lines.append(f"{r:02d} │ " + " │ ".join(cells))
        return "\n".join(lines)

    # ---- sample
    def sample_bytes(self, s):
        return self.data[s.offset:s.offset + s.length]

    def save_wav(self, s, path, rate=PAL_C3):
        """Sampel jako WAV (8 bit mono). Amiga: dane ze znakiem, WAV 8 bit: bez znaku – dodajemy 128."""
        raw = self.sample_bytes(s)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(1)
            w.setframerate(rate)
            w.writeframes(bytes((b + 128) & 0xFF for b in raw))
        return len(raw)

    def summary(self):
        lines = [f"Tytuł:          {self.title or '—'}",
                 f"Znacznik:       {self.signature}",
                 f"Kanały:         {self.channels}",
                 f"Długość utworu: {self.song_length} pozycji (restart {self.restart})",
                 f"Patterny:       {self.patterns}",
                 "Kolejność:      " + " ".join(f"{p:02d}" for p in self.order[:self.song_length])]
        used = [s for s in self.samples if s.length]
        lines.append(f"Sample:         {len(used)} z {len(self.samples)}, razem "
                     f"{sum(s.length for s in used)} B")
        if self.truncated:
            lines.append("Uwaga:          plik jest ucięty – końca sampli brakuje")
        names = [s for s in self.samples if s.name]
        if names:
            lines += ["", "Nazwy sampli (muzycy często pisali tu pozdrowienia):"]
            lines += [f"  {s.nr:2}. {s.name}" for s in names]
        return "\n".join(lines)


def note_name(period):
    if not period:
        return "---"
    best = min(range(len(PERIODS)), key=lambda i: abs(PERIODS[i] - period))
    if abs(PERIODS[best] - period) > PERIODS[best] * 0.03:    # okres spoza tabeli (oktawa 0/4 albo efekty)
        k = 0
        p = period
        while p > 880 and k > -3:
            p //= 2
            k -= 1
        while p < 110 and k < 3 and p:
            p *= 2
            k += 1
        best = min(range(len(PERIODS)), key=lambda i: abs(PERIODS[i] - p))
        return f"{NOTES[best % 12]}{best // 12 + 1 + k}"
    return f"{NOTES[best % 12]}{best // 12 + 1}"


def load(path, limit=16 * 1024 * 1024):
    with open(path, "rb") as f:
        return Module(f.read(limit))
