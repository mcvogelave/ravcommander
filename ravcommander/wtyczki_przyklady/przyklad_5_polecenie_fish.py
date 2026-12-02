"""Przykład 5: wynik polecenia powłoki (fish) w oknie.

Uczy: rc.uruchom(..., czekaj=True) – program czeka na koniec polecenia i oddaje tekst.
Tutaj: rozmiar podfolderów (du), posortowany od największego.
"""
import shlex


@polecenie("Przykład: rozmiary folderów (du)", ikona="view-statistics")
def rozmiary(rc):
    foldery = [p for p in rc.zaznaczone if p.is_dir()] or [rc.folder]
    # shlex.quote chroni nazwy ze spacjami i znakami specjalnymi
    lista = " ".join(shlex.quote(str(p)) for p in foldery)
    tekst = rc.uruchom(f"du -sh {lista} | sort -rh", czekaj=True)
    rc.pokaz_tekst("Rozmiary", tekst)
