"""Disassembler 6502 (C64) i 68000 (Amiga) – wersja 1.5.

Czysty Python, bez zależności. Używany w edytorze hex (panel „Disassembler”).

    for ins in disasm_6502(dane, adres_bazowy, ile=100): print(ins.text)
    for ins in disasm_68k(dane, adres_bazowy, ile=100): ...

Każda instrukcja to `Ins(addr, size, raw, text, target)`: `addr` – adres w pamięci (bazowy + przesunięcie),
`size` – liczba bajtów, `text` – mnemonik z argumentami, `target` – adres skoku/wywołania (albo None).

Dodatkowo: `detect(path, head)` zgaduje procesor i adres bazowy (PRG z C64 – adres ładowania,
plik wykonywalny Amigi – początek pierwszego hunka kodu), `basic_sys(head)` czyta adres z „SYS 2061”.
"""
from collections import namedtuple

Ins = namedtuple("Ins", "addr size raw text target")

# ============================================================== 6502
# tryby adresowania: (format, długość argumentu)
_M = {
    "imp": ("", 0), "acc": ("A", 0), "imm": ("#${:02X}", 1), "zp": ("${:02X}", 1), "zpx": ("${:02X},X", 1),
    "zpy": ("${:02X},Y", 1), "izx": ("(${:02X},X)", 1), "izy": ("(${:02X}),Y", 1), "abs": ("${:04X}", 2),
    "abx": ("${:04X},X", 2), "aby": ("${:04X},Y", 2), "ind": ("(${:04X})", 2), "rel": ("${:04X}", 1),
}

_OPS_6502 = {}


def _def6502(spec):
    for item in spec.split():
        code, name, mode = item.split(":")
        _OPS_6502[int(code, 16)] = (name, mode)


_def6502("""
00:BRK:imp 01:ORA:izx 05:ORA:zp 06:ASL:zp 08:PHP:imp 09:ORA:imm 0A:ASL:acc 0D:ORA:abs 0E:ASL:abs
10:BPL:rel 11:ORA:izy 15:ORA:zpx 16:ASL:zpx 18:CLC:imp 19:ORA:aby 1D:ORA:abx 1E:ASL:abx
20:JSR:abs 21:AND:izx 24:BIT:zp 25:AND:zp 26:ROL:zp 28:PLP:imp 29:AND:imm 2A:ROL:acc 2C:BIT:abs 2D:AND:abs 2E:ROL:abs
30:BMI:rel 31:AND:izy 35:AND:zpx 36:ROL:zpx 38:SEC:imp 39:AND:aby 3D:AND:abx 3E:ROL:abx
40:RTI:imp 41:EOR:izx 45:EOR:zp 46:LSR:zp 48:PHA:imp 49:EOR:imm 4A:LSR:acc 4C:JMP:abs 4D:EOR:abs 4E:LSR:abs
50:BVC:rel 51:EOR:izy 55:EOR:zpx 56:LSR:zpx 58:CLI:imp 59:EOR:aby 5D:EOR:abx 5E:LSR:abx
60:RTS:imp 61:ADC:izx 65:ADC:zp 66:ROR:zp 68:PLA:imp 69:ADC:imm 6A:ROR:acc 6C:JMP:ind 6D:ADC:abs 6E:ROR:abs
70:BVS:rel 71:ADC:izy 75:ADC:zpx 76:ROR:zpx 78:SEI:imp 79:ADC:aby 7D:ADC:abx 7E:ROR:abx
81:STA:izx 84:STY:zp 85:STA:zp 86:STX:zp 88:DEY:imp 8A:TXA:imp 8C:STY:abs 8D:STA:abs 8E:STX:abs
90:BCC:rel 91:STA:izy 94:STY:zpx 95:STA:zpx 96:STX:zpy 98:TYA:imp 99:STA:aby 9A:TXS:imp 9D:STA:abx
A0:LDY:imm A1:LDA:izx A2:LDX:imm A4:LDY:zp A5:LDA:zp A6:LDX:zp A8:TAY:imp A9:LDA:imm AA:TAX:imp AC:LDY:abs AD:LDA:abs AE:LDX:abs
B0:BCS:rel B1:LDA:izy B4:LDY:zpx B5:LDA:zpx B6:LDX:zpy B8:CLV:imp B9:LDA:aby BA:TSX:imp BC:LDY:abx BD:LDA:abx BE:LDX:aby
C0:CPY:imm C1:CMP:izx C4:CPY:zp C5:CMP:zp C6:DEC:zp C8:INY:imp C9:CMP:imm CA:DEX:imp CC:CPY:abs CD:CMP:abs CE:DEC:abs
D0:BNE:rel D1:CMP:izy D5:CMP:zpx D6:DEC:zpx D8:CLD:imp D9:CMP:aby DD:CMP:abx DE:DEC:abx
E0:CPX:imm E1:SBC:izx E4:CPX:zp E5:SBC:zp E6:INC:zp E8:INX:imp E9:SBC:imm EA:NOP:imp EC:CPX:abs ED:SBC:abs EE:INC:abs
F0:BEQ:rel F1:SBC:izy F5:SBC:zpx F6:INC:zpx F8:SED:imp F9:SBC:aby FD:SBC:abx FE:INC:abx
""")

# nieoficjalne („illegal”) rozkazy, których używają gry i dema – pokazywane małymi literami
_def6502("""
03:slo:izx 07:slo:zp 0F:slo:abs 13:slo:izy 17:slo:zpx 1B:slo:aby 1F:slo:abx
23:rla:izx 27:rla:zp 2F:rla:abs 33:rla:izy 37:rla:zpx 3B:rla:aby 3F:rla:abx
43:sre:izx 47:sre:zp 4F:sre:abs 53:sre:izy 57:sre:zpx 5B:sre:aby 5F:sre:abx
63:rra:izx 67:rra:zp 6F:rra:abs 73:rra:izy 77:rra:zpx 7B:rra:aby 7F:rra:abx
83:sax:izx 87:sax:zp 8F:sax:abs 97:sax:zpy
A3:lax:izx A7:lax:zp AF:lax:abs B3:lax:izy B7:lax:zpy BF:lax:aby
C3:dcp:izx C7:dcp:zp CF:dcp:abs D3:dcp:izy D7:dcp:zpx DB:dcp:aby DF:dcp:abx
E3:isc:izx E7:isc:zp EF:isc:abs F3:isc:izy F7:isc:zpx FB:isc:aby FF:isc:abx
0B:anc:imm 2B:anc:imm 4B:alr:imm 6B:arr:imm CB:axs:imm EB:sbc:imm
1A:nop:imp 3A:nop:imp 5A:nop:imp 7A:nop:imp DA:nop:imp FA:nop:imp
80:nop:imm 82:nop:imm 89:nop:imm C2:nop:imm E2:nop:imm 04:nop:zp 44:nop:zp 64:nop:zp
14:nop:zpx 34:nop:zpx 54:nop:zpx 74:nop:zpx D4:nop:zpx F4:nop:zpx 0C:nop:abs
1C:nop:abx 3C:nop:abx 5C:nop:abx 7C:nop:abx DC:nop:abx FC:nop:abx
""")

_JUMPS_6502 = {"JSR", "JMP"}


def disasm_6502(data, base=0, count=200, start=0):
    """Dekoduje `count` rozkazów z `data` od indeksu `start`. Adres = base + indeks."""
    out = []
    i = start
    n = len(data)
    while i < n and len(out) < count:
        op = data[i]
        addr = (base + i) & 0xFFFF
        if op not in _OPS_6502:
            out.append(Ins(base + i, 1, data[i:i + 1], f".byte ${op:02X}", None))
            i += 1
            continue
        name, mode = _OPS_6502[op]
        fmt, ln = _M[mode]
        if i + 1 + ln > n:
            out.append(Ins(base + i, n - i, data[i:n], ".byte " + ",".join(f"${b:02X}" for b in data[i:n]), None))
            break
        arg = data[i + 1] if ln == 1 else (data[i + 1] | data[i + 2] << 8 if ln == 2 else 0)
        target = None
        if mode == "rel":
            arg = (addr + 2 + (arg - 256 if arg > 127 else arg)) & 0xFFFF
            target = arg
        elif name in _JUMPS_6502 and mode == "abs":
            target = arg
        text = name + (" " + fmt.format(arg) if fmt else "")
        out.append(Ins(base + i, 1 + ln, data[i:i + 1 + ln], text, target))
        i += 1 + ln
    return out


# ============================================================== 68000
_SIZES = {0: ".b", 1: ".w", 2: ".l"}
_CC = ["t", "f", "hi", "ls", "cc", "cs", "ne", "eq", "vc", "vs", "pl", "mi", "ge", "lt", "gt", "le"]


class _Need(Exception):
    """Za mało bajtów na całą instrukcję."""


class _R:
    """Czytnik słów big-endian z pozycją."""

    def __init__(self, data, pos):
        self.d, self.p = data, pos

    def w(self):
        if self.p + 2 > len(self.d):
            raise _Need
        v = self.d[self.p] << 8 | self.d[self.p + 1]
        self.p += 2
        return v

    def sw(self):
        v = self.w()
        return v - 0x10000 if v & 0x8000 else v

    def l(self):
        return self.w() << 16 | self.w()


def _hex(v, signed=False):
    if signed and v < 0:
        return f"-${-v:X}"
    return f"${v:X}"


def _ea(r, mode, reg, size, pc):
    """Tekst adresowania. size: 0/1/2 (b/w/l) – potrzebny dla #immediate. Zwraca (tekst, adres_docelowy|None)."""
    if mode == 0:
        return f"d{reg}", None
    if mode == 1:
        return f"a{reg}", None
    if mode == 2:
        return f"(a{reg})", None
    if mode == 3:
        return f"(a{reg})+", None
    if mode == 4:
        return f"-(a{reg})", None
    if mode == 5:
        return f"{_hex(r.sw(), True)}(a{reg})", None
    if mode == 6:
        return _index(r, f"a{reg}"), None
    if reg == 0:
        v = r.sw()
        return f"{_hex(v & 0xFFFFFFFF if v < 0 else v)}.w", (v & 0xFFFFFFFF)
    if reg == 1:
        v = r.l()
        return f"{_hex(v)}.l", v
    if reg == 2:
        here = r.p
        v = r.sw()
        t = (pc + here + v) & 0xFFFFFFFF
        return f"{_hex(t)}(pc)", t
    if reg == 3:
        return _index(r, "pc"), None
    if reg == 4:
        if size == 0:
            return f"#{_hex(r.w() & 0xFF)}", None
        if size == 1:
            return f"#{_hex(r.w())}", None
        return f"#{_hex(r.l())}", None
    raise ValueError


def _index(r, base):
    ext = r.w()
    disp = ext & 0xFF
    disp = disp - 256 if disp > 127 else disp
    xr = ("a" if ext & 0x8000 else "d") + str(ext >> 12 & 7)
    xs = ".l" if ext & 0x800 else ".w"
    return f"{_hex(disp, True)}({base},{xr}{xs})"


def _regs(mask, reverse=False):
    """Lista rejestrów MOVEM, np. d0-d3/a6."""
    if reverse:
        mask = int(f"{mask:016b}"[::-1], 2)
    names = [f"d{i}" for i in range(8)] + [f"a{i}" for i in range(8)]
    out, i = [], 0
    while i < 16:
        if mask >> i & 1:
            j = i
            while j + 1 < 16 and mask >> (j + 1) & 1 and (j + 1) // 8 == i // 8:
                j += 1
            out.append(names[i] if i == j else f"{names[i]}-{names[j]}")
            i = j + 1
        else:
            i += 1
    return "/".join(out) or "0"


def _dec68k(r, pc):
    """Jedna instrukcja. Zwraca (tekst, cel). Nieznane – ValueError."""
    op = r.w()
    hi = op >> 12
    sz2 = op >> 6 & 3
    mode, reg = op >> 3 & 7, op & 7
    rx = op >> 9 & 7

    def ea(m=mode, rg=reg, s=sz2):
        return _ea(r, m, rg, s, pc)[0]

    if hi == 0:
        if op & 0x100:                                       # bity dynamiczne / MOVEP
            if mode == 1:
                s = ".l" if op & 0x40 else ".w"
                d = r.sw()
                if op & 0x80:
                    return f"movep{s} d{rx},{_hex(d, True)}(a{reg})", None
                return f"movep{s} {_hex(d, True)}(a{reg}),d{rx}", None
            name = ["btst", "bchg", "bclr", "bset"][sz2]
            return f"{name} d{rx},{ea(s=0)}", None
        sub = op >> 9 & 7
        if sub == 4:                                         # bity statyczne
            name = ["btst", "bchg", "bclr", "bset"][sz2]
            bit = r.w() & 0xFF
            return f"{name} #{bit},{ea(s=0)}", None
        names = {0: "ori", 1: "andi", 2: "subi", 3: "addi", 5: "eori", 6: "cmpi"}
        if sub in names and sz2 != 3:
            if op & 0x3F == 0x3C:                            # do CCR / SR
                v = r.w()
                return f"{names[sub]} #{_hex(v & 0xFF if sz2 == 0 else v)},{'ccr' if sz2 == 0 else 'sr'}", None
            imm = _ea(r, 7, 4, sz2, pc)[0]
            return f"{names[sub]}{_SIZES[sz2]} {imm},{ea()}", None
        raise ValueError
    if hi in (1, 2, 3):                                      # MOVE / MOVEA
        s = {1: 0, 3: 1, 2: 2}[hi]
        src = ea(s=s)
        dmode, dreg = op >> 6 & 7, rx
        dst = _ea(r, dmode, dreg, s, pc)[0]
        if dmode == 1:
            if s == 0:
                raise ValueError
            return f"movea{_SIZES[s]} {src},{dst}", None
        return f"move{_SIZES[s]} {src},{dst}", None
    if hi == 4:
        if op == 0x4E71:
            return "nop", None
        if op == 0x4E75:
            return "rts", None
        if op == 0x4E73:
            return "rte", None
        if op == 0x4E77:
            return "rtr", None
        if op == 0x4E70:
            return "reset", None
        if op == 0x4E76:
            return "trapv", None
        if op == 0x4AFC:
            return "illegal", None
        if op == 0x4E72:
            return f"stop #{_hex(r.w())}", None
        if op & 0xFFF0 == 0x4E40:
            return f"trap #{op & 15}", None
        if op & 0xFFF8 == 0x4E50:
            return f"link a{reg},#{_hex(r.sw(), True)}", None
        if op & 0xFFF8 == 0x4E58:
            return f"unlk a{reg}", None
        if op & 0xFFF0 == 0x4E60:
            return (f"move.l a{reg},usp" if not op & 8 else f"move.l usp,a{reg}"), None
        if op & 0xFFC0 == 0x4E80:
            t, tgt = _ea(r, mode, reg, 2, pc)
            return f"jsr {t}", tgt
        if op & 0xFFC0 == 0x4EC0:
            t, tgt = _ea(r, mode, reg, 2, pc)
            return f"jmp {t}", tgt
        if op & 0xFFB8 == 0x4880 and mode == 0:
            return f"ext{'.l' if op & 0x40 else '.w'} d{reg}", None
        if op & 0xFB80 == 0x4880:                            # MOVEM
            mask = r.w()
            s = ".l" if op & 0x40 else ".w"
            if op & 0x400:
                return f"movem{s} {ea(s=1)},{_regs(mask)}", None
            return f"movem{s} {_regs(mask, reverse=(mode == 4))},{ea(s=1)}", None
        if op & 0xF1C0 == 0x41C0:
            t, tgt = _ea(r, mode, reg, 2, pc)
            return f"lea {t},a{rx}", tgt
        if op & 0xF1C0 == 0x4180:
            return f"chk.w {ea(s=1)},d{rx}", None
        if op & 0xFFF8 == 0x4840:
            return f"swap d{reg}", None
        if op & 0xFFC0 == 0x4840:
            t, tgt = _ea(r, mode, reg, 2, pc)
            return f"pea {t}", tgt
        if op & 0xFFC0 == 0x4800:
            return f"nbcd {ea(s=0)}", None
        if op & 0xFFC0 == 0x40C0:
            return f"move sr,{ea(s=1)}", None
        if op & 0xFFC0 == 0x44C0:
            return f"move {ea(s=1)},ccr", None
        if op & 0xFFC0 == 0x46C0:
            return f"move {ea(s=1)},sr", None
        if op & 0xFFC0 == 0x4AC0:
            return f"tas {ea(s=0)}", None
        names = {0x40: "negx", 0x42: "clr", 0x44: "neg", 0x46: "not", 0x4A: "tst"}
        n = names.get(op >> 8)
        if n and sz2 != 3:
            return f"{n}{_SIZES[sz2]} {ea()}", None
        raise ValueError
    if hi == 5:
        if sz2 == 3:
            cc = _CC[op >> 8 & 15]
            if mode == 1:
                d = r.sw()
                t = (pc + r.p - 2 + d) & 0xFFFFFFFF
                return f"db{cc} d{reg},{_hex(t)}", t
            return f"s{cc} {ea(s=0)}", None
        q = rx or 8
        return f"{'subq' if op & 0x100 else 'addq'}{_SIZES[sz2]} #{q},{ea()}", None
    if hi == 6:
        cc = op >> 8 & 15
        d = op & 0xFF
        here = r.p
        if d == 0:
            d, s = r.sw(), ".w"
        else:
            d, s = (d - 256 if d > 127 else d), ".s"
        t = (pc + here + d) & 0xFFFFFFFF
        name = "bra" if cc == 0 else "bsr" if cc == 1 else "b" + _CC[cc]
        return f"{name}{s} {_hex(t)}", t
    if hi == 7:
        if op & 0x100:
            raise ValueError
        v = op & 0xFF
        return f"moveq #{_hex(v - 256 if v > 127 else v, True)},d{rx}", None
    if hi in (8, 12):                                        # OR/DIV/SBCD  AND/MUL/ABCD/EXG
        if sz2 == 3:
            name = ("divs.w" if op & 0x100 else "divu.w") if hi == 8 else ("muls.w" if op & 0x100 else "mulu.w")
            return f"{name} {ea(s=1)},d{rx}", None
        if op & 0x1F0 == 0x100:
            name = "sbcd" if hi == 8 else "abcd"
            return (f"{name} -(a{reg}),-(a{rx})" if op & 8 else f"{name} d{reg},d{rx}"), None
        if hi == 12 and op & 0x130 == 0x100:
            m = op >> 3 & 0x1F
            if m == 0x08:
                return f"exg d{rx},d{reg}", None
            if m == 0x09:
                return f"exg a{rx},a{reg}", None
            if m == 0x11:
                return f"exg d{rx},a{reg}", None
        name = "or" if hi == 8 else "and"
        if op & 0x100:
            return f"{name}{_SIZES[sz2]} d{rx},{ea()}", None
        return f"{name}{_SIZES[sz2]} {ea()},d{rx}", None
    if hi in (9, 13):                                        # SUB / ADD
        name = "sub" if hi == 9 else "add"
        if sz2 == 3:
            s = 2 if op & 0x100 else 1
            return f"{name}a{_SIZES[s]} {ea(s=s)},a{rx}", None
        if op & 0x130 == 0x100:
            x = name + "x" + _SIZES[sz2]
            return (f"{x} -(a{reg}),-(a{rx})" if op & 8 else f"{x} d{reg},d{rx}"), None
        if op & 0x100:
            return f"{name}{_SIZES[sz2]} d{rx},{ea()}", None
        return f"{name}{_SIZES[sz2]} {ea()},d{rx}", None
    if hi == 11:                                             # CMP / CMPA / CMPM / EOR
        if sz2 == 3:
            s = 2 if op & 0x100 else 1
            return f"cmpa{_SIZES[s]} {ea(s=s)},a{rx}", None
        if op & 0x100:
            if mode == 1:
                return f"cmpm{_SIZES[sz2]} (a{reg})+,(a{rx})+", None
            return f"eor{_SIZES[sz2]} d{rx},{ea()}", None
        return f"cmp{_SIZES[sz2]} {ea()},d{rx}", None
    if hi == 14:                                             # przesunięcia i obroty
        names = ["as", "ls", "rox", "ro"]
        lr = "l" if op & 0x100 else "r"
        if sz2 == 3:
            return f"{names[op >> 9 & 3]}{lr} {ea(s=1)}", None
        n = names[op >> 3 & 3]
        cnt = f"d{rx}" if op & 0x20 else f"#{rx or 8}"
        return f"{n}{lr}{_SIZES[sz2]} {cnt},d{reg}", None
    if hi == 10:
        return f"dc.w ${op:04X}  ; line-A", None
    if hi == 15:
        return f"dc.w ${op:04X}  ; line-F", None
    raise ValueError


def disasm_68k(data, base=0, count=200, start=0):
    """Dekoduje `count` rozkazów 68000 (big-endian) od indeksu `start` (wyrównane do 2)."""
    out = []
    i = start & ~1
    n = len(data)
    while i + 1 < n and len(out) < count:
        r = _R(data, i)
        try:
            text, tgt = _dec68k(r, base)
            size = r.p - i
        except _Need:
            break
        except (ValueError, KeyError):
            text, tgt, size = f"dc.w ${data[i] << 8 | data[i + 1]:04X}", None, 2
        # mnemonik i argumenty rozdzielone tabulacją dla wyrównania
        if " " in text and not text.startswith("dc.w"):
            a, b = text.split(" ", 1)
            text = f"{a:<8}{b}"
        out.append(Ins(base + i, size, data[i:i + size], text, tgt))
        i += size
    return out


def disasm(cpu, data, base=0, count=200, start=0):
    if cpu == "68000":
        return disasm_68k(data, base, count, start)
    return disasm_6502(data, base, count, start)


# ============================================================== rozpoznawanie
def amiga_code_hunks(data):
    """Plik wykonywalny Amigi (HUNK_HEADER $3F3): lista (przesunięcie_w_pliku, długość) hunków CODE."""
    import struct
    if len(data) < 24 or data[:4] != b"\x00\x00\x03\xf3":
        return []
    try:
        p = 4
        while True:                                          # nazwy bibliotek (zwykle brak)
            n = struct.unpack_from(">I", data, p)[0]
            p += 4
            if n == 0:
                break
            p += n * 4
        table, first, last = struct.unpack_from(">III", data, p)
        p += 12 + (last - first + 1) * 4
        out = []
        while p + 8 <= len(data):
            t = struct.unpack_from(">I", data, p)[0] & 0x3FFFFFFF
            p += 4
            if t in (0x3E9, 0x3EA):                          # CODE, DATA
                n = struct.unpack_from(">I", data, p)[0] & 0x3FFFFFFF
                p += 4
                if t == 0x3E9:
                    out.append((p, n * 4))
                p += n * 4
            elif t == 0x3EB:                                 # BSS
                p += 4
            elif t in (0x3EC, 0x3ED, 0x3EE):                 # RELOC32/16/8
                while True:
                    n = struct.unpack_from(">I", data, p)[0]
                    p += 4
                    if n == 0:
                        break
                    p += 4 + n * 4
            elif t == 0x3F2:                                 # END
                continue
            elif t in (0x3F0, 0x3F1, 0x3E7, 0x3E8):          # SYMBOL, DEBUG, UNIT, NAME
                if t == 0x3F0:
                    while True:
                        n = struct.unpack_from(">I", data, p)[0]
                        p += 4
                        if n == 0:
                            break
                        p += (n & 0xFFFFFF) * 4 + 4
                else:
                    n = struct.unpack_from(">I", data, p)[0]
                    p += 4 + n * 4
            else:
                break
        return out
    except struct.error:
        return out if "out" in locals() else []


def basic_sys(data):
    """PRG z BASIC-iem „10 SYS 2061”: adres z pierwszego SYS (albo None). `data` – plik od adresu ładowania."""
    if len(data) < 8:
        return None
    body = data[2:200]
    i = body.find(b"\x9e")                                  # token SYS
    if i < 0:
        return None
    num = b""
    for c in body[i + 1:i + 12]:
        if c in b" (":
            if num:
                break
            continue
        if 48 <= c <= 57:
            num += bytes([c])
        else:
            break
    return int(num) if num else None


def detect(path, head):
    """(procesor, adres_bazowy, przesunięcie_kodu_w_pliku, opis) dla pliku. head – pierwsze bajty (≥ 64 KB)."""
    low = str(path).lower()
    hunks = amiga_code_hunks(head)
    if hunks:
        off = hunks[0][0]
        return "68000", -off, off, f"plik wykonywalny Amigi, kod od 0x{off:X} (hunk 0 = adres 0)"
    if low.endswith((".prg", ".p00")) or (len(head) > 2 and head[0] == 0x01 and head[1] == 0x08):
        skip = 26 if low.endswith(".p00") else 0
        if len(head) > skip + 2:
            load = head[skip] | head[skip + 1] << 8
            sys = basic_sys(head[skip:])
            off = skip + 2
            if sys and load <= sys < load + len(head):
                return ("6502", load - off, skip + 2 + (sys - load),
                        f"PRG C64, ładowany od ${load:04X}, start SYS {sys} (${sys:04X})")
            return "6502", load - off, off, f"PRG C64, ładowany od ${load:04X}"
    if low.endswith((".adf", ".hdf", ".exe", ".library", ".device")) or low.endswith(".68k"):
        return "68000", 0, 0, ""
    if low.endswith((".d64", ".d71", ".d81", ".t64", ".crt", ".bin", ".rom", ".sid", ".6502")):
        return "6502", 0, 0, ""
    return "6502", 0, 0, ""
