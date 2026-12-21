"""Zrzuty pamięci emulatorów dla szukacza wartości (wersja 1.6).

Zamiast szukać w zapisie gry (którego wiele gier nie ma), robisz w emulatorze „snapshot” (zrzut stanu)
po każdej zmianie, np. liczby żyć. Ten moduł wyciąga z niego pamięć komputera, a szukacz pokazuje wyniki
jako prawdziwe adresy w pamięci C64 albo Amigi ($0400…, $00C1A2…) – takie, jakie wpiszesz w monitorze
emulatora (VICE: Alt+H, „> 0810 05”) albo w Action Replay.

Obsługiwane:
  * VICE (x64, x64sc, x128…) .vsf – moduł C64MEM: 64 KB RAM, nieskompresowany (zmiana wartości działa),
  * WinUAE / FS-UAE / Amiberry .uss – fragmenty CRAM (Chip RAM), BRAM (Slow RAM), FRAM (Fast RAM);
    zwykle skompresowane, więc tylko szukanie (zmienisz wartość w monitorze emulatora).
"""
import struct
import zlib

VICE_MAGIC = b"VICE Snapshot File\x1a"
UAE_MAGIC = b"ASF "


class Memory:
    """Pamięć ze zrzutu: bytes `ram`, adres pierwszego bajtu `base`, gdzie leży w pliku (`file_off`, None = skompresowana),
    `label` – opis, `width` – ile cyfr hex w adresie."""

    def __init__(self, ram, base, file_off, label, width=4):
        self.ram, self.base, self.file_off, self.label, self.width = ram, base, file_off, label, width

    def addr(self, off):
        return f"${self.base + off:0{self.width}X}"

    def to_file(self, off):
        return None if self.file_off is None else self.file_off + off


def _vice(data):
    if not data.startswith(VICE_MAGIC):
        return None
    p = len(VICE_MAGIC) + 2
    machine = data[p:p + 16].split(b"\0")[0].decode("latin-1")
    p += 16
    if data[p:p + 12] == b"VICE Version":                       # VICE 3.x: dopisana wersja programu
        p += 13 + 4 + 4
    while p + 22 <= len(data):
        name = data[p:p + 16].split(b"\0")[0].decode("latin-1")
        size = struct.unpack_from("<I", data, p + 18)[0]
        if size < 22:
            break
        if name in ("C64MEM", "C128MEM") and p + 22 + 4 + 65536 <= len(data):
            off = p + 22 + 4                       # CPUDATA, CPUDIR, EXROM, GAME, potem 64 KB RAM
            return Memory(data[off:off + 65536], 0, off, f"VICE ({machine}), pamięć C64")
        p += size
    return None


def _uae(data):
    if not data.startswith(UAE_MAGIC):
        return None
    parts = {}
    p = 0
    while p + 12 <= len(data):
        name = data[p:p + 4].decode("latin-1", "replace")
        length, flags = struct.unpack_from(">II", data, p + 4)
        if length < 12:
            break
        body = data[p + 12:p + length]
        if name in ("CRAM", "BRAM", "FRAM"):
            if flags & 1:
                try:
                    ram, off = zlib.decompress(body[4:]), None
                except zlib.error:
                    ram, off = None, None
            else:
                ram, off = body, p + 12
            if ram is not None:
                parts[name] = (ram, off)
        p += (length + 3) & ~3
    if "CRAM" not in parts:
        return None
    ram, off = parts["CRAM"]
    note = "" if off is not None else " (skompresowana – tylko szukanie)"
    return Memory(ram, 0, off, f"stan UAE/Amiberry, Chip RAM {len(ram) // 1024} KB{note}", width=6)


def detect(data):
    """Memory albo None, gdy to nie jest znany zrzut emulatora."""
    try:
        return _vice(data) or _uae(data)
    except (struct.error, UnicodeError):
        return None


def is_dump(path):
    try:
        with open(path, "rb") as f:
            head = f.read(20)
    except OSError:
        return False
    return head.startswith(VICE_MAGIC) or head.startswith(UAE_MAGIC)
