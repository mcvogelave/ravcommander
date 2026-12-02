"""Przykład 2: liczenie linii w plikach tekstowych.

Uczy: pętli for, sprawdzania rozszerzenia, czytania pliku, obsługi błędów (try/except)
i pokazywania wyniku w większym oknie.
"""

# Rozszerzenia, które uznajemy za tekst. Dopisz swoje, np. ".bas" dla programów C64 w tekście.
TEKSTOWE = {".txt", ".md", ".py", ".sh", ".fish", ".ini", ".cfg", ".json", ".bas", ".asm", ".s"}


@polecenie("Przykład: policz linie", skrot="Ctrl+Alt+L", ikona="format-list-ordered")
def policz_linie(rc):
    wynik = []
    razem = 0
    for plik in rc.zaznaczone:
        if plik.is_dir() or plik.suffix.lower() not in TEKSTOWE:
            continue                                  # pomiń foldery i inne pliki
        try:
            linie = len(plik.read_text(errors="replace").splitlines())
        except OSError as e:                          # np. brak dostępu
            wynik.append(f"{plik.name}: błąd ({e})")
            continue
        razem += linie
        wynik.append(f"{linie:8}  {plik.name}")      # :8 = wyrównaj do 8 znaków
    if not wynik:
        rc.pasek("Zaznacz pliki tekstowe (" + ", ".join(sorted(TEKSTOWE)) + ")")
        return
    wynik.append(f"{razem:8}  RAZEM")
    rc.pokaz_tekst("Liczba linii", "\n".join(wynik))
