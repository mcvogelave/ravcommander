"""Disassembler całego pliku do .asm (wersja 1.6).

6502 (C64) – plik dla 64tass, który po ponownym skompilowaniu daje TEN SAM plik bajt w bajt:
  * `* = $0801` z adresu ładowania PRG (bajty ładowania dopisze 64tass sam, gdy plik ma być PRG – opcja --cbm-prg),
  * etykiety `L_xxxx` przy celach skoków i odwołań wewnątrz programu, `L_xxxx+n`, gdy adres trafia w środek rozkazu,
  * znane procedury KERNAL-a pod nazwami (CHROUT, GETIN…),
  * rozkazy nieoficjalne i bajty, których nie da się zdekodować, jako `.byte` (z opisem w komentarzu),
  * adresy < $100 w trybach absolutnych wymuszone przez `@w` (inaczej 64tass skróciłby rozkaz do strony zerowej),
  * BASIC przed adresem z SYS zostaje jako `.byte` (to nie jest kod maszynowy).
68000 (Amiga) – plik dla vasm (vasmm68k_mot): każdy hunk kodu jako `section code,code`, etykiety przy celach
  skoków, nierozpoznane słowa jako `dc.w`. Służy do czytania i przeróbek; relokacje i hunki danych nie są
  odtwarzane, więc ponowna kompilacja nie da identycznego pliku wykonywalnego.
"""
import re
import time
from pathlib import Path

from . import disasm

KERNAL = {
    0xFF81: "CINT", 0xFF84: "IOINIT", 0xFF87: "RAMTAS", 0xFF8A: "RESTOR", 0xFF90: "SETMSG", 0xFFB7: "READST",
    0xFFBA: "SETLFS", 0xFFBD: "SETNAM", 0xFFC0: "OPEN", 0xFFC3: "CLOSE", 0xFFC6: "CHKIN", 0xFFC9: "CHKOUT",
    0xFFCC: "CLRCHN", 0xFFCF: "CHRIN", 0xFFD2: "CHROUT", 0xFFD5: "LOAD", 0xFFD8: "SAVE", 0xFFDB: "SETTIM",
    0xFFDE: "RDTIM", 0xFFE1: "STOP", 0xFFE4: "GETIN", 0xFFE7: "CLALL", 0xFFEA: "UDTIM", 0xFFF0: "PLOT",
    0xE544: "CLRSCR", 0xEA31: "IRQ_KERNAL", 0xEA81: "IRQ_END",
}
_ADDR4 = re.compile(r"\$([0-9A-F]{4})")


def _bytes_lines(data, addr, comment=""):
    out = []
    for i in range(0, len(data), 8):
        chunk = data[i:i + 8]
        out.append(f"        .byte {', '.join(f'${b:02x}' for b in chunk)}"
                   + (f"   ; {comment}" if comment and i == 0 else f"   ; ${addr + i:04x}"))
    return out


def export_6502(data, base, code_off, name=""):
    """data – cały plik, base – adres bajtu 0 pliku (PRG: ładowanie − 2), code_off – gdzie zaczyna się kod.
    Zwraca tekst .asm dla 64tass."""
    prg = base + 2 >= 0 and code_off >= 2 and len(data) > 2 and (data[0] | data[1] << 8) == base + 2
    first = 2 if prg else 0
    start, end = base + first, base + len(data)
    # 1) dekodowanie od początku kodu do końca pliku
    ins = disasm.disasm_6502(data, base, count=len(data), start=code_off)
    starts = {i.addr for i in ins}
    # 2) etykiety: cele skoków i adresy 4-cyfrowe wewnątrz programu
    refs = set()
    for i in ins:
        if i.text[:3].isupper() or i.text.startswith(".byte"):
            for m in _ADDR4.finditer(i.text):
                a = int(m.group(1), 16)
                if start <= a < end:
                    refs.add(a)
    label = {}
    for a in sorted(refs):
        if a in starts:
            label[a] = f"L_{a:04x}"
    sorted_starts = sorted(starts)

    def name_for(a):
        if a in label:
            return label[a]
        if base + code_off <= a < end:
            # środek rozkazu albo dane przed kodem: najbliższy wcześniejszy początek + przesunięcie
            import bisect
            k = bisect.bisect_right(sorted_starts, a) - 1
            if k >= 0:
                b = sorted_starts[k]
                label.setdefault(b, f"L_{b:04x}")
                return f"{label[b]}+{a - b}"
        return KERNAL.get(a)

    body = []
    # BASIC / dane przed kodem
    if code_off > first:
        body += [f"; --- bajty przed kodem (np. BASIC z SYS) od ${start:04x}"]
        body += _bytes_lines(data[first:code_off], start)
        body.append("")
    for i in ins:
        lab = label.get(i.addr)
        if lab:
            body.append(f"{lab}:")
        t = i.text
        if t.startswith(".byte") or not t[:3].isupper():
            # nieoficjalny rozkaz albo bajt: zostawiamy bajty, żeby kompilacja dała identyczny wynik
            body += _bytes_lines(i.raw, i.addr, comment=t if not t.startswith(".byte") else "")
            continue
        op, _, arg = t.partition(" ")
        arg = arg.lower()
        m = re.search(r"\$([0-9a-f]{4})", arg)
        if m:
            a = int(m.group(1), 16)
            nm = name_for(a)
            if nm:
                arg = arg[:m.start()] + nm + arg[m.end():]
            elif a < 0x100 and i.size == 3 and not arg.startswith("("):
                arg = arg[:m.start()] + "@w " + arg[m.start():]        # wymuś adres 16-bitowy
        line = f"        {op.lower()} {arg}".rstrip()
        body.append(f"{line:<36}; ${i.addr:04x}  {' '.join(f'{b:02x}' for b in i.raw)}")
    # nazwy KERNAL-a użyte w programie
    used = sorted({a for a, n in KERNAL.items() if any(re.search(rf"\b{n}\b", ln) for ln in body)})
    head = [f"; {name} – disassembler Rav Commandera, {time.strftime('%Y-%m-%d %H:%M')}",
            "; Kompilacja (ten sam plik bajt w bajt):",
            f";   64tass {'--cbm-prg' if prg else '--nostart'} -o {Path(name).stem or 'wynik'}"
            f"{'.prg' if prg else '.bin'} {Path(name).stem or 'wynik'}.asm", ""]
    head += [f"{KERNAL[a]:<12}= ${a:04x}" for a in used]
    if used:
        head.append("")
    head.append(f"        * = ${start:04x}")
    head.append("")
    return "\n".join(head + body) + "\n"


def export_68k(data, base, code_off, name=""):
    """Kod 68000: hunki kodu pliku Amigi albo cały plik od code_off. Tekst dla vasmm68k_mot."""
    hunks = disasm.amiga_code_hunks(data)
    parts = hunks or [(code_off, len(data) - code_off)]
    out = [f"; {name} – disassembler Rav Commandera, {time.strftime('%Y-%m-%d %H:%M')}",
           "; Do czytania i przeróbek: relokacje i hunki danych nie są odtworzone.",
           f";   vasmm68k_mot -Fhunkexe -no-opt -o {Path(name).stem or 'wynik'} {Path(name).stem or 'wynik'}.s", ""]
    for h, (off, length) in enumerate(parts):
        chunk = data[off:off + length]
        b = 0 if hunks else base + off
        ins = disasm.disasm_68k(chunk, b, count=len(chunk))
        starts = {i.addr for i in ins}
        targets = {i.target for i in ins if i.target is not None and i.target in starts}
        lab = {a: f"h{h}_{a:06x}" for a in sorted(targets)}
        out.append(f"        section code{h},code" if hunks else f"        org ${b:x}")
        out.append("")
        for i in ins:
            if i.addr in lab:
                out.append(f"{lab[i.addr]}:")
            t = i.text
            if i.target is not None and i.target in lab:
                t = re.sub(rf"\$0*{i.target:X}\b", lab[i.target], t, count=1)
            out.append(f"        {t:<40}; {i.addr:06x}")
        done = sum(i.size for i in ins)
        if done < len(chunk):
            rest = chunk[done:]
            for k in range(0, len(rest), 16):
                out.append("        dc.b " + ",".join(f"${x:02x}" for x in rest[k:k + 16]))
        out.append("")
    return "\n".join(out) + "\n"


def export(cpu, data, base, code_off, name=""):
    return export_68k(data, base, code_off, name) if cpu == "68000" else export_6502(data, base, code_off, name)
