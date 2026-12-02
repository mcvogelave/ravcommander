"""Przykład 4: kopia zapasowa zaznaczonych plików z datą w nazwie.

Uczy: modułów z biblioteki Pythona (datetime, shutil), składania nazw, wyboru z listy.
Np. „gra.adf” → „gra 2026-12-02 14-30.adf” w tym samym albo w drugim panelu.
"""
import shutil
from datetime import datetime


@polecenie("Przykład: kopia z datą", ikona="document-save-as")
def kopia_z_data(rc):
    if not rc.zaznaczone:
        rc.pasek("Zaznacz pliki do skopiowania")
        return
    gdzie = rc.wybierz("Gdzie zrobić kopię?", ["W tym samym folderze", "W drugim panelu"])
    if gdzie is None:
        return
    cel = rc.folder if gdzie.startswith("W tym") else rc.drugi_folder
    znacznik = datetime.now().strftime("%Y-%m-%d %H-%M")
    for plik in rc.zaznaczone:
        nowy = cel / f"{plik.stem} {znacznik}{plik.suffix}"
        if plik.is_dir():
            shutil.copytree(plik, nowy)
        else:
            shutil.copy2(plik, nowy)                  # copy2 zachowuje datę pliku
    rc.odswiez()
    rc.pasek(f"Kopie gotowe w {cel}")
