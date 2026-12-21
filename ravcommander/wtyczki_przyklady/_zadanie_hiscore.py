"""ZADANIE 2 dla Rava (wersja 1.7): tabela rekordów (hi-score) z dyskietki C64.

Plik zaczyna się od „_”, więc Rav Commander go POMIJA. Gdy go uzupełnisz, zmień nazwę na
hiscore.py i naciśnij Ctrl+Alt+R. Polecenie pojawi się w Narzędzia → Wtyczki.

Plik do ćwiczeń: ~/Projekty/ravcommander/zadania/hiscore_test.d64 – wejdź Enterem, zaznacz HISCORE.prg.
Opis zadania: ~/Projekty/ravcommander/zadania/zadanie-2-hiscore.md

Budowa pliku HISCORE:
    0–1   adres ładowania ($C000)
    2–3   znaczek „HI”
    4–    10 wpisów po 11 bajtów: 8 bajtów imienia (kody ekranowe C64) + 3 bajty punktów (BCD)
"""

WPIS = 11          # bajtów na jeden wpis
IMIE = 8           # z tego bajtów na imię
ILE = 10           # wpisów w tabeli


def litera(kod):
    """Jeden kod ekranowy C64 → jedna litera (tekst).

    KROK 1: kody 1–26 to litery A–Z. Podpowiedź: chr(65) to „A”, więc o ile trzeba przesunąć kod?
    KROK 2: kod 32 to spacja, a kody 48–57 to cyfry – tu wystarczy chr(kod).
    KROK 3: każdy inny kod zamień na „?” – od razu zobaczysz, gdy coś pójdzie źle.
    """
    return "?"


def bcd(bajty):
    """Punkty zapisane w BCD (np. b"\\x09\\x84\\x50") → liczba (98450).

    KROK 4: każdy bajt to dwie cyfry. Górna cyfra: bajt >> 4, dolna: bajt & 15 (albo bajt % 16).
    KROK 5: składaj liczbę cyfra po cyfrze: wynik = wynik * 10 + cyfra
            (tak samo jak przy wpisywaniu liczby na kalkulatorze).
    """
    wynik = 0
    return wynik


def czytaj_tabele(dane):
    """Zwraca listę (imię, punkty) albo None, gdy to nie jest plik z rekordami."""
    # KROK 6: sprawdź znaczek: bajty 2 i 3 muszą być b"HI". Gdy nie są – return None.

    tabela = []
    for n in range(ILE):
        poczatek = 4 + n * WPIS
        # KROK 7: wytnij imię (IMIE bajtów od `poczatek`) i zamień każdy bajt funkcją litera().
        #         Podpowiedź: "".join(...) skleja litery w napis, a .strip() obcina spacje z końca.
        # KROK 8: wytnij 3 bajty punktów (zaraz za imieniem) i zamień je funkcją bcd().
        # KROK 9: tabela.append((imie, punkty))
        pass
    return tabela


@polecenie("Tabela rekordów (zadanie)", ikona="games-highscores")
def hiscore(rc):
    pliki = rc.rozpakuj(rc.zaznaczone)          # plik z dyskietki → prawdziwy plik do czytania
    if not pliki:
        rc.komunikat("Zaznacz plik z rekordami (np. HISCORE.prg w dyskietce hiscore_test.d64).")
        return
    dane = pliki[0].read_bytes()
    tabela = czytaj_tabele(dane)
    if tabela is None:
        rc.komunikat("To nie wygląda na tabelę rekordów (brak znaczka „HI”).")
        return
    wiersze = []
    for miejsce, (imie, punkty) in enumerate(tabela, 1):
        # f"{punkty:06d}" – liczba zawsze na 6 cyfrach, z zerami z przodu (jak w grze)
        wiersze.append(f"{miejsce:2}. {imie:<10} {punkty:06d}")
    rc.pokaz_tekst("Tabela rekordów – " + pliki[0].name, "\n".join(wiersze))
