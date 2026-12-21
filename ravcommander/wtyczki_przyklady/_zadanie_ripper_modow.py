"""ZADANIE dla Rava (wersja 1.6): ripper modułów ProTrackera – wtyczka według artykułu
„Jak wyjąć moduł Amosem?” (XTD/Mystic, Magazyn Amiga 2/1996, str. 26).

Plik zaczyna się od „_”, więc Rav Commander go POMIJA. Gdy go uzupełnisz, zmień nazwę na
ripper_modow.py i naciśnij Ctrl+Alt+R. Polecenie pojawi się w Narzędzia → Wtyczki.

Cel: zaznaczasz plik (obraz dyskietki .adf, plik gry, zrzut pamięci), a wtyczka znajduje w nim
moduły ProTrackera i zapisuje każdy do drugiego panelu jako „mod.Tytuł”.

Budowa modułu ProTrackera (adresy liczone od początku modułu, czyli od A0 z artykułu):
     0– 19   tytuł utworu (20 znaków, zakończony bajtem 0)
    20–949   31 sampli po 30 bajtów:   +0 nazwa (22), +22 DŁUGOŚĆ (2 bajty = SŁOWO, w słowach!),
                                       +24 finetune, +25 głośność, +26 pętla start, +28 pętla długość
   950       długość utworu (liczba pozycji, 1–128)
   951       restart (ProTracker zawsze wpisuje tu 127)
   952–1079  kolejność patternów (128 bajtów, numery patternów)
  1080–1083  znaczek „M.K.”
  1084–      patterny po 1024 bajty (64 wiersze × 4 kanały × 4 bajty), potem dane sampli

Plik do ćwiczeń: ~/Projekty/ravcommander/zadania/dane_z_modulami.bin – są w nim dwa prawdziwe
moduły, a między nimi fałszywe „M.K.”, którego ripper NIE powinien wyciąć.
Opis zadania krok po kroku: ~/Projekty/ravcommander/zadania/zadanie-1-ripper-modow.md
"""


def slowo(dane, adres):
    """Dwa bajty jako jedna liczba, najpierw starszy (tak liczy procesor Amigi, 68000)."""
    return dane[adres] << 8 | dane[adres + 1]


def tytul(dane, adres):
    """Tytuł modułu: 20 bajtów od początku, do pierwszego bajtu 0."""
    return dane[adres:adres + 20].split(b"\0")[0].decode("latin-1").strip()


def szukaj_modulow(dane):
    """Zwraca listę (adres_początku, długość, tytuł) wszystkich modułów znalezionych w `dane`."""
    wyniki = []
    poz = dane.find(b"M.K.")              # pierwszy znaczek „M.K.” (−1 = nie ma)
    while poz != -1:
        a0 = poz - 1080                   # tu powinien zaczynać się moduł (artykuł: A0 = A − 1080)

        # KROK 1: a0 nie może być ujemne (znaczek za blisko początku pliku) – wtedy to nie moduł.

        # KROK 2: długość utworu (bajt pod a0 + 950) musi być od 1 do 128.

        # KROK 3: najwyższy numer patternu = max() z bajtów od a0 + 952 do a0 + 1079.
        #         Musi być ≤ 63. Podpowiedź: dane[a0 + 952:a0 + 1080] to wycinek z tymi bajtami.

        # KROK 4: długość części z patternami. UWAGA – w artykule jest tu mały błąd do znalezienia:
        #         patterny są numerowane od 0, więc ile ich jest, gdy najwyższy ma numer B?

        # KROK 5: długość sampli = suma po 31 samplach: slowo(dane, a0 + 42 + n * 30) * 2
        #         (n od 0 do 30). Drugi błąd w artykule: AMOS-owe Peek czyta 1 bajt, a długość to słowo.

        # KROK 6: jeśli cały moduł mieści się w pliku (a0 + długość ≤ len(dane)), dopisz do wyników:
        #         wyniki.append((a0, dlugosc, tytul(dane, a0)))

        poz = dane.find(b"M.K.", poz + 4)  # szukaj następnego znaczka za tym
    return wyniki


@polecenie("Ripper modułów (zadanie)", ikona="audio-x-generic")
def ripper(rc):
    pliki = rc.rozpakuj(rc.zaznaczone)
    if not pliki:
        rc.komunikat("Zaznacz plik, w którym szukać modułów (np. .adf albo plik gry).")
        return
    raport = []
    for plik in pliki:
        dane = plik.read_bytes()
        for a0, dlugosc, nazwa in szukaj_modulow(dane):
            # KROK 7: zapisz moduł do drugiego panelu jako „mod.<nazwa>”:
            #   cel = rc.drugi_folder / f"mod.{nazwa or 'bez_nazwy'}"
            #   cel.write_bytes(dane[a0:a0 + dlugosc])
            # (bonus: gdy plik o tej nazwie już jest, dopisz numer)
            raport.append(f"{plik.name}: 0x{a0:X}  {dlugosc} B  „{nazwa}”")
    rc.pokaz_tekst("Ripper modułów", "\n".join(raport) or "Nie znaleziono modułów.")
    rc.odswiez()
