"""Przykład 6 (wersja 1.5): własny podgląd pod F3 – pliki CSV jako tabela.

Uczy: dekoratora @podglad, modułu csv z biblioteki Pythona i pokazywania tabeli.
Zaznacz plik .csv i naciśnij F3 (albo włącz widok „Podgląd” w drugim panelu).

Jeśli wolisz zwykły podgląd tekstowy CSV – zmień nazwę tego pliku na _przyklad_6_podglad_csv.py
(pliki zaczynające się od „_” są pomijane) i naciśnij Ctrl+Alt+R.
"""
import csv

NAJWIECEJ_WIERSZY = 2000          # dłuższe pliki pokazujemy tylko w części, żeby podgląd był szybki


@podglad("*.csv", "*.tsv", nazwa="Tabela CSV")
def tabela_csv(plik, p):
    # plik – Path do pliku, p – obiekt, przez który budujemy podgląd (p.tabela, p.tekst, p.obraz…)
    tekst = plik.read_text(errors="replace")
    try:
        dialekt = csv.Sniffer().sniff(tekst[:4096])   # zgadnij separator: , ; albo tabulator
    except csv.Error:
        dialekt = csv.excel_tab if plik.suffix.lower() == ".tsv" else csv.excel
    wiersze = list(csv.reader(tekst.splitlines(), dialekt))
    if not wiersze:
        return False                  # False = „to nie dla mnie” – Rav Commander pokaże zwykły podgląd
    naglowki = wiersze[0]
    dane = wiersze[1:NAJWIECEJ_WIERSZY + 1]
    # każdy wiersz musi mieć tyle komórek, co nagłówek – brakujące uzupełniamy pustymi
    dane = [w + [""] * (len(naglowki) - len(w)) for w in dane]
    p.tabela(naglowki, dane)
    p.pasek(f"{len(wiersze) - 1} wierszy, {len(naglowki)} kolumn, separator „{dialekt.delimiter}”")
