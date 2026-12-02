"""Przykład 1: najprostsza wtyczka.

Pokazuje okienko z liczbą zaznaczonych plików i nazwą folderu.
Spróbuj: zmień tekst komunikatu, zapisz plik i naciśnij Ctrl+Alt+R.
"""


# Dekorator @polecenie robi z funkcji polecenie programu.
# "Przykład: witaj" – tak polecenie nazywa się w menu Narzędzia → Wtyczki.
@polecenie("Przykład: witaj", ikona="face-smile")
def witaj(rc):
    ile = len(rc.zaznaczone)          # len() = długość listy
    if ile == 0:
        rc.komunikat(f"Cześć! Jesteś w folderze:\n{rc.folder}\n\nNic nie zaznaczono.")
    else:
        # weźmy nazwy maksymalnie 10 pierwszych plików
        nazwy = [p.name for p in rc.zaznaczone[:10]]
        rc.komunikat("Zaznaczone pliki:\n\n" + "\n".join(nazwy))
