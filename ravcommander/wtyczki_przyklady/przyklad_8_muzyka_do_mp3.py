"""Przykład 8 (wersja 1.6): muzyka z Amigi i C64 (MOD, XM, S3M, IT, SID…) do MP3.

Uczy: wybierania plików po rozszerzeniu, czytania tytułu z nagłówka pliku (bajty → tekst),
budowania polecenia powłoki dla wielu plików i uruchamiania go w Konsole (widać postęp).

Jak działa: zaznacz moduły i/lub pliki SID, a MP3 trafią do folderu w DRUGIM panelu.
  moduły (MOD/XM/S3M/IT/MED/OKT…) → openmpt123 nagrywa WAV → lame robi MP3,
  SID (C64)                       → sidplayfp nagrywa WAV  → lame robi MP3.
Potrzebne programy:  sudo pacman -S libopenmpt sidplayfp lame
"""
import tempfile

MODULY = {".mod", ".xm", ".s3m", ".it", ".med", ".okt", ".mptm", ".669", ".mtm", ".stm", ".far", ".ult"}


def rodzaj(plik):
    """'mod', 'sid' albo None. Amigowe moduły często mają nazwę „mod.Tytuł” zamiast „Tytuł.mod”."""
    nazwa = plik.name.lower()
    if plik.suffix.lower() == ".sid":
        return "sid"
    if plik.suffix.lower() in MODULY or nazwa.startswith("mod."):
        return "mod"
    return None


def napis(bajty):
    """Bajty z nagłówka → tekst: ucinamy na pierwszym bajcie zero i zbędnych spacjach."""
    return bajty.split(b"\0")[0].decode("latin-1").strip()


def tagi(plik, typ):
    """Tytuł i autor z nagłówka pliku (do opisu MP3). Brak danych → nazwa pliku."""
    with open(plik, "rb") as f:
        glowa = f.read(0x80)
    tytul, autor = "", ""
    if typ == "sid" and glowa[:4] in (b"PSID", b"RSID"):
        tytul = napis(glowa[0x16:0x36])           # nazwa utworu: 32 bajty od adresu $16
        autor = napis(glowa[0x36:0x56])           # autor: kolejne 32 bajty
    elif glowa[:17] == b"Extended Module: ":    # XM (FastTracker 2): tytuł od 17. bajtu
        tytul = napis(glowa[17:37])
    elif plik.suffix.lower() == ".mod" or plik.name.lower().startswith("mod."):
        tytul = napis(glowa[:20])                 # ProTracker: tytuł w pierwszych 20 bajtach
    return tytul or plik.stem, autor


def q(tekst):
    """Napis w apostrofach dla fish – żeby spacje i znaki specjalne w nazwach nie psuły polecenia."""
    return "'" + str(tekst).replace("\\", "\\\\").replace("'", "\\'") + "'"


def nazwa_mp3(plik, folder, zajete):
    """mod.Tytul → Tytul.mp3, utwor.sid → utwor.mp3; gdy nazwa zajęta, dopisujemy (2), (3)…"""
    stem = plik.name[4:] if plik.name.lower().startswith("mod.") else plik.stem
    cel, n = folder / f"{stem}.mp3", 2
    while cel.exists() or cel in zajete:
        cel, n = folder / f"{stem} ({n}).mp3", n + 1
    zajete.add(cel)
    return cel


@polecenie("Przykład: muzyka MOD/SID do MP3", ikona="audio-x-generic")
def do_mp3(rc):
    pliki = [p for p in rc.rozpakuj(rc.zaznaczone) if rodzaj(p)]
    if not pliki:
        rc.komunikat("Zaznacz moduły (.mod, .xm, .s3m, .it, mod.*) albo pliki .sid.")
        return
    brak = [prog for prog, potrzebny in (("lame", True),
                                         ("openmpt123", any(rodzaj(p) == "mod" for p in pliki)),
                                         ("sidplayfp", any(rodzaj(p) == "sid" for p in pliki)))
            if potrzebny and not rc.jest_program(prog)]
    if brak:
        rc.blad("Brakuje programów: " + ", ".join(brak) + "\n\nsudo pacman -S libopenmpt sidplayfp lame")
        return

    jakosc = rc.wybierz("Jakość MP3:", ["192 kbit/s", "320 kbit/s", "zmienna (VBR, ok. 190 kbit/s)"])
    if jakosc is None:
        return
    opcje_lame = {"192 kbit/s": "-b 192", "320 kbit/s": "-b 320"}.get(jakosc, "-V 2")

    sekundy = "0"
    if any(rodzaj(p) == "sid" for p in pliki):
        # SID-y często grają w kółko bez końca, więc trzeba podać długość nagrania
        sekundy = rc.zapytaj("Ile sekund nagrać z każdego utworu SID?", "180")
        if not sekundy or not sekundy.isdigit():
            return

    folder = rc.drugi_folder
    tmp = tempfile.mkdtemp(prefix="rc-mp3-")
    wav = f"{tmp}/utwor.wav"
    zajete = set()
    linie = []
    for i, plik in enumerate(pliki, 1):
        typ = rodzaj(plik)
        tytul, autor = tagi(plik, typ)
        cel = nazwa_mp3(plik, folder, zajete)
        if typ == "mod":
            nagraj = f"openmpt123 --batch --quiet --force -o {q(wav)} {q(plik)}"
        else:
            nagraj = f"sidplayfp -q -t{sekundy} -w{q(wav)} {q(plik)}"
        opis = f"--tt {q(tytul)}" + (f" --ta {q(autor)}" if autor else "")
        linie.append(f"echo {q(f'[{i}/{len(pliki)}] {plik.name}')}")
        linie.append(f"{nagraj} >/dev/null 2>&1; and lame --quiet {opcje_lame} {opis} {q(wav)} {q(cel)}"
                     f"; and echo {q('   → ' + cel.name)}; or echo '   ✗ nie udało się'")
    linie.append(f"rm -rf {q(tmp)}")
    linie.append("echo; echo 'Gotowe.'")
    rc.uruchom("; ".join(linie), terminal=True)
    rc.pasek(f"Konwersja {len(pliki)} plików do MP3 w Konsole → {folder}")
