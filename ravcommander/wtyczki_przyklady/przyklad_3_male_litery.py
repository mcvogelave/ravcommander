"""Przykład 3: zmiana nazw zaznaczonych plików na małe litery.

Uczy: pytania użytkownika o zgodę, zmiany nazwy (Path.rename), odświeżania panelu.
Uwaga: ta wtyczka naprawdę zmienia nazwy plików – sprawdź ją najpierw na kopii.
"""


@polecenie("Przykład: nazwy małymi literami", ikona="format-text-lowercase")
def male_litery(rc):
    do_zmiany = [p for p in rc.zaznaczone if p.name != p.name.lower()]
    if not do_zmiany:
        rc.pasek("Wszystkie zaznaczone nazwy są już pisane małymi literami")
        return
    if not rc.pytanie(f"Zmienić nazwy {len(do_zmiany)} plików na małe litery?"):
        return                                        # użytkownik kliknął „Nie”
    zmienione = 0
    for plik in do_zmiany:
        nowy = plik.with_name(plik.name.lower())
        if nowy.exists() and nowy != plik:
            rc.blad(f"{nowy.name} już istnieje – pomijam {plik.name}")
            continue
        plik.rename(nowy)
        zmienione += 1
    rc.odswiez()
    rc.pasek(f"Zmieniono nazwy: {zmienione}")
