# Rav Commander

Wersja 2.01 · 31 grudnia 2026 · kierownik projektu: Rav · kodowanie: Klaudiusz

Dwuokienkowy menedżer plików w stylu klasycznych commanderów (Python + PySide6/Qt).

## Co nowego w 2.01 (31 grudnia 2026)

- **Zmiana nazwy na zajętą** (F2, kliknięcie nazwy, Shift+F6): zamiast samego komunikatu „już istnieje” jest wybór:
  **Zastąp** (istniejący plik idzie do kosza), **Zmień nazwę** (gotowa propozycja, np. „1 (2).RPP”) albo **Anuluj**.
- **Shift+F6** nie zastępuje już po cichu pliku o tej samej nazwie – wcześniej stary plik znikał bez pytania i bez kosza.

## Co nowego w 2.0 (21 grudnia 2026)

Wersja tylko z poprawkami – po długich testach 1.9, bez nowych funkcji.

- **Upuszczanie plików spoza programu na górny pasek** (np. z Dolphina) nie sypie już błędami
  („QDragLeaveEvent has no attribute mimeData” w dzienniku błędów).
- **Nowy katalog (F7) i Utwórz nowy** od razu stają na swoim miejscu wg sortowania, a nie na dole listy.
  Kto woli po staremu (nowy element na dole, łatwo go znaleźć), wyłącza to w Opcjach → Operacje na plikach.
- **Kopiowanie dużych plików**: pasek pokazuje prawdziwy postęp zapisu na dysk. Wcześniej Linux zbierał dane
  w pamięci, pasek dochodził do 100%, a dysk (zwłaszcza pendrive) zapisywał jeszcze przez minuty.
  Na końcu dużego pliku okno pokazuje chwilę „zapisuję na dysk…”.
- **Anulowanie pakowania** usuwa wszystko, co ta operacja zaczęła: niedokończone archiwum, części
  (`.001`, `.z01` …), pliki tymczasowe `zi…` programu zip i archiwa skończone wcześniej w tej samej operacji.
  Działa też dla nazw z nawiasami `[ ]`.
- **Kółko myszy w widokach Ikony i Zwarty** przewija wolniej: jeden ząbek = jeden rząd ikon (Ikony)
  albo jedna kolumna (Zwarty), zamiast trzech.
- **Powrót z podfolderu** (W górę, Backspace) ustawia listę tak, jak była: zaznaczony folder zostaje
  w tym samym miejscu ekranu, zamiast lądować na samym dole.
- **Dodaj ulubiony program** pokazuje listę programów z menu KDE (z wyszukiwaniem) zamiast drzewka folderów.
  Przycisk „Z pliku…” zostaje. Program (plik wykonywalny albo `.desktop`) można też przeciągnąć z panelu na górny pasek.
- **Porządki w menu**: Odśwież (Ctrl+R) i Wyrównaj panele są w menu **Widok**, Zapamiętaj układ w menu
  **Ustawienia**, a w **Narzędziach** grupy są oddzielone kreskami: ogólne, muzyka w tle, porównania i hex,
  narzędzia C64 i dyskietek (edytor znaków, szukacz wartości, sektory, taśmy, obrazek na C64).

## Co nowego w 1.9 (7 grudnia 2026)

Ostatnia wersja z nowymi funkcjami – następna (2.0) będzie już tylko z poprawkami.

Poprawka po testach 1.8:

- **Tapeta jest kopiowana**, a nie przenoszona – oryginał zostaje na swoim miejscu. Jeśli ten sam plik już jest
  w katalogu tapet, program go nie dubluje.

Nowe:

- **Na taśmę C64 (PRG → WAV)** (**Ctrl+Alt+W**, PPM na plikach .prg/.tap): dźwięk do nagrania na kasetę i wczytania
  na prawdziwym C64 zwykłym `LOAD`. Kilka programów po kolei na jednej taśmie, zapis też do .tap.
- **Odczytaj taśmę C64 (WAV → TAP/PRG)** (PPM na pliku .wav): nagranie z magnetofonu zamienione na .tap i pliki .prg.
- **Taśmy .tap i .t64 jak foldery** – wchodzisz do środka i kopiujesz programy jak z dyskietki.
- **Obrazek na C64** (**Ctrl+Alt+K**, PPM na obrazku): PNG/JPG → Koala, Art Studio albo program .prg, który po
  `LOAD` i `RUN` sam pokazuje obrazek.
- **Pomoc → Sprawdź program**: które programy systemowe są, których brakuje, i gotowe polecenie instalacji.
- **Dziennik błędów**: okno „Coś poszło nie tak” z przyciskiem **Kopiuj szczegóły**, Pomoc → Dziennik błędów.
- **Ustawienia → Zrób kopię ustawień / Przywróć ustawienia z kopii** (.zip).
- **Przywracanie po awarii**: gdy program się wysypie, przy następnym starcie proponuje ostatnie zakładki.

Szczegóły w rozdziałach „Taśmy C64”, „Obrazek na C64” i „Bezpieczeństwo pracy” na końcu dokumentu.

## Co nowego w 1.8 (7 grudnia 2026)

Poprawki po testach Rava:

- **PDF jak DjVu**: tryb **Ciągły** (strony jedna pod drugą) i **Strona** (cała strona w oknie, ruch kółka = następna
  strona), przyciski ◀ ▶, „strona 3 z 120”. Program pamięta wybór. Strony są ostre także po powiększeniu (Ctrl+kółko).
- **Muzykę w tle zawsze da się zatrzymać**: przycisk ⏹ na pasku, **Narzędzia → Zatrzymaj muzykę** albo **Ctrl+Alt+End**
  (zatrzymuje też muzykę z podglądu F3), a gdy coś gra – „Zatrzymaj muzykę” na samej górze menu pod PPM.

Nowe:

- **Ustaw jako tapetę na** (PPM na obrazku, PPM w podglądzie obrazka, w pokazie slajdów): Ekran 1, Ekran 2, …,
  Wszystkie ekrany, a dla każdego tryb – przycięta, dopasowana, rozciągnięta, wyśrodkowana, kafelki – i **Retro:
  ostre piksele**. Szczegóły w rozdziale „Tapety i pokaz slajdów”.
- **Pokaz slajdów** (Ctrl+Alt+I, przycisk w podglądzie obrazka, PPM na obrazku albo folderze).
- **Pokaz tapet z folderu** – tapeta KDE zmienia się co X minut (PPM na folderze).
- **Moduły MOD pod F3**: karty **Sample** (nazwy z pozdrowieniami, długość, głośność, pętla; odsłuch i zapis do WAV)
  i **Patterny** (nuty, sample i efekty każdego wiersza).
- **Edytor znaków C64** (Ctrl+Alt+C): cały font 256 znaków, .bin/.prg/.png.
- **Pomoc → Sprawdź aktualizacje**: porównanie z wersją na GitHubie.

## Co nowego w 1.7 (5 grudnia 2026)

- **Porównanie spisów** (**Ctrl+Alt+L**): co przybyło, co zniknęło i co się zmieniło między dwoma spisami tego samego
  folderu. **Szukaj w spisach** (**Ctrl+Alt+F**): jedna nazwa we wszystkich spisach naraz („na którym dysku mam tę grę?”).
  Dwuklik w wyniku otwiera spis w panelu dokładnie w tym miejscu.
- **Odtwarzacz muzyki w tle** (**Ctrl+Alt+P**, PPM → Odtwarzaj w tle): moduły MOD/XM/S3M/IT, SID-y z C64 i zwykłe MP3/OGG/FLAC.
  Pasek z przyciskami i playlistą pojawia się nad przyciskami funkcji, muzyka gra dalej, gdy przeglądasz pliki.
- **Edytor sprite'ów i znaków C64** w karcie Grafika C64 edytora hex: rysowanie myszką, narzędzia (wyczyść, odbij,
  negatyw, przesuń), zmiana kolorów, zapis do .png albo .bin, wczytanie .bin.
- **Porównanie dwóch zrzutów emulatora w hex** (Ctrl+Shift+F3 na dwóch snapshotach VICE .vsf albo UAE .uss):
  porównuje samą pamięć komputera i pokazuje adresy C64/Amigi (`$0810`) z opisem miejsca (ekran, SID, program…).
- **Konwersja grafik retro hurtem**: obrazki IFF/ILBM z Amigi i Koala Painter z C64 w oknie Konwertuj grafiki
  (Ctrl+Shift+G), np. do PNG. Przy powiększaniu piksele zostają ostre.
- **Sesje** (Przejdź → Sesje): zapisane zestawy zakładek obu paneli. **Ctrl+Alt+S** zapisuje bieżący układ,
  **Ctrl+Alt+1…9** przełącza jednym skrótem.
- **Zadanie 2 do nauki Pythona**: czytnik tabeli rekordów z dyskietki C64 (kody ekranowe i liczby BCD),
  w folderze `zadania/` i jako szkielet wtyczki.
- Poprawki: **Ctrl+F** otwiera szukanie plików. Po zmianie nazwy plik od razu staje na swoim miejscu na liście.
  **Delete w Koszu** usuwa na zawsze (z pytaniem), zamiast wrzucać plik do kosza drugi raz. Gdy kosz nie działa
  (np. dysk z Windows albo pendrive), program wyjaśnia dlaczego i pyta, czy usunąć na zawsze. **F5, gdy oba panele
  pokazują ten sam folder**, pyta, zanim zrobi kopie z dopiskiem „(2)”.

## Co nowego w 1.6 (3 grudnia 2026)

- **Podgląd DjVu z płynnym przewijaniem**: tryb **Ciągły** (strony jedna pod drugą jak w PDF-ie, następna wjeżdża
  od dołu) i tryb **Strona** (cała strona w oknie, każdy ruch kółka = następna strona). Przełączniki są na dole
  podglądu, program pamięta wybór.
- **Spis folderu albo serwera** (**Ctrl+Shift+L**, Narzędzia → Zrób spis folderu…): raz skanujesz np. udział
  na drugim komputerze i masz plik spisu, który otwiera się w panelu jak folder, także gdy tamten komputer
  jest wyłączony. Do tego drzewko .txt. Rozdział „Spis folderu”.
- **Muzyka MOD/SID do MP3**: nowa przykładowa wtyczka (Narzędzia → Wtyczki → „Przykład: muzyka MOD/SID do MP3”).
  Zaznaczone moduły i pliki SID trafiają jako MP3 do folderu w drugim panelu, z tytułem i autorem w opisie.
- **Porównanie katalogów**: dwuklik na różniącym się pliku otwiera porównanie z plikiem po drugiej stronie,
  tekstowe albo w hex dla plików binarnych.
- **Sektory dyskietki**: przy blokach Amigi widać, czy suma kontrolna jest dobra, a przycisk **Popraw sumy kontrolne**
  przelicza je po ręcznej edycji. Mapa sama się odświeża po zapisie.
- **Grafika C64 w edytorze hex**: karta pokazuje bajty od kursora jako sprite'y (24×21) albo znaki (8×8), w hires lub
  multicolor. Klik w obrazek przenosi do jego bajtów, więc można tak szukać grafiki w grach.
- **Disassembler do pliku**: **Zapisz .asm…** zapisuje cały program z etykietami. Wersja 6502 jest dla 64tass i kompiluje
  się z powrotem do identycznego pliku, a wersja 68000 dla vasm służy do czytania.
- **Szukacz wartości na zrzutach emulatora**: zamiast zapisów gry możesz podać snapshoty z VICE (.vsf) albo
  WinUAE/Amiberry (.uss). Wyniki są wtedy adresami w pamięci C64/Amigi, gotowymi do wpisania w monitorze emulatora.

## Co nowego w 1.5 (2 grudnia 2026)

- **Szukacz wartości w zapisach gier** (**Ctrl+Shift+W**, Narzędzia): „było 3 życia, jest 2” w kilku zapisach,
  zostają tylko pasujące adresy; od razu zakładka albo nowa wartość w pliku. Rozdział „Szukacz wartości”.
- **Zakładki w edytorze hex**: nazwane adresy (np. „życia = 0x1A3”) z bieżącą wartością, pamiętane dla każdego pliku.
- **Disassembler 6502 i 68000** w edytorze hex i w podglądzie F3 (przycisk **Disasm**): programy C64 (PRG, start z SYS)
  i Amigi (pliki wykonywalne), skoki dwuklikiem.
- **Sektory dyskietki** (**Ctrl+Shift+B**, PPM na .d64/.d71/.d81/.adf): mapa sektorów z kolorami (wolne, pliki, katalog,
  BAM), bajty sektora w hex, łańcuchy sektorów i edycja z kopią `.bak`.
- **Porównanie plików tekstowych** (**Ctrl+Shift+K**): dwa pliki obok siebie, kolory jak w Kompare, przenoszenie zmian
  na drugą stronę i zapis.
- **Wtyczki z własnym podglądem F3** (`@podglad("*.koa")`): tekst, tabela, HTML albo obrazek z pikseli.
  Nowe przykłady: tabela CSV i obrazki Koala Paintera z C64.

## Co nowego w 1.4 (2 grudnia 2026)

Etap 2 i 3 (retro, archiwa, sieć):

- **Zapis na dyskietki i dyski Amigi/C64**: F5/F6, F8 i F7 wewnątrz `.adf`, `.d64` i (po ostrzeżeniu) `.hdf`,
  nowa pusta dyskietka (Plik → Utwórz nowy). Rozdział „Zapis na obrazy dysków”.
- **Nowe formaty jak foldery**: .lha, .lzx, .dms, Atari .st/.msa, ZX .tap/.tzx, dyski Maca, MacBinary;
  ikony `.info` jako miniatury, dźwięki 8SVX w podglądzie.
- **Zapis do ZIP i 7z jak do folderu**: kopiowanie do archiwum, usuwanie z niego i nowy folder w środku.
- **Serwery SFTP/FTP** (**Ctrl+Shift+N**, menu Przejdź, widok Sieć): zapisane połączenia otwierane w panelu.
- **Pakiet do AUR** przygotowany w `packaging/aur` (do wysłania, gdy kod będzie publiczny).

Etap 1:

- **Podgląd hex pod F3**: pliki, dla których nie ma innego podglądu, pokazują się jako bajty (adres, hex, tekst).
  Przycisk **Hex** w podglądzie pokazuje szesnastkowo każdy plik (aż go wyłączysz). Szukanie tekstu albo bajtów
  i „Idź do adresu” są nad listą bajtów.
- **Edytor hex** (**Ctrl+Shift+F4** albo przycisk **Edytuj hex** w podglądzie): nadpisywanie bajtów, cofanie,
  szukanie, kopia `plik.bak` przed zapisem. **Dwa pliki obok siebie** (Ctrl+Shift+F3): różnice na czerwono,
  F7 skacze do następnej, lista wszystkich różnic z wartościami (np. szukanie żyć w zapisie gry). Rozdział „Edytor hex”.
- **Wtyczki w Pythonie**: własne polecenia w `~/.config/rav-commander/wtyczki/` – z przykładami i opisem po polsku.
  Rozdział „Wtyczki”.
- **Porównywanie katalogów w panelach** (**Shift+F2**): różnice zaznaczone kolorami w obu panelach i pasek
  z przyciskami **Kopiuj →**, **← Kopiuj** i **⇄ Synchronizuj** (jednym kliknięciem, starsze pliki nie są nadpisywane).
- **Kolejka kopiowania**: następne kopiowanie czeka, aż skończy się poprzednie (przycisk **Start od razu** w jego okienku).
  Wyłączysz w Opcjach → Operacje na plikach.
- **Szukanie duplikatów** (**Ctrl+Shift+D**, Narzędzia): jednakowe pliki w folderze (i w drugim panelu),
  zaznaczanie kopii „oprócz najstarszego/najnowszego” i przeniesienie ich do kosza.

## Co nowego w 1.3 (1 grudnia 2026)

- **Dyski Amigi z PFS3 i SFS**: partycje z systemem plików PFS3 (też PFS2/PDS) i SFS (Smart File System) na
  dyskach `.hdf` otwierasz jak zwykłe foldery, tak samo jak OFS/FFS. Działa też dyskietka `.adf` sformatowana pod PFS3.
- **Podgląd plików C64 pod F3**: program `.prg` w BASIC-u jako listing (jak po LIST), `.seq` jako tekst PETSCII,
  a obraz dyskietki `.d64/.d71/.d81` jako katalog po `LOAD"$",8`. Przycisk **abc/ABC** przełącza zestaw znaków.
- **Uruchom w emulatorze** (prawy przycisk myszy albo **Shift+F3**): pliki C64 w VICE, dyskietki, dyski i gry
  WHDLoad (`.lha`) Amigi w **Amiberry** (albo FS-UAE do wyboru). Ustawisz to w **Opcje → Emulatory i 3D**.
- **Ścieżka jako „okruszki”**: każdy folder w pasku ścieżki to przycisk, strzałka **›** rozwija podfoldery.
  Kliknięcie w puste miejsce paska albo **Ctrl+L** pozwala wpisać ścieżkę. Wyłączysz to w Widok → „Ścieżka jako okruszki”.
- **Historia folderów pod Alt+↓** (jak w Total Commanderze) i przycisk ▾ na końcu paska ścieżki.
- **Muzyka C64 i Amigi w podglądzie**: `.sid` (tytuł, autor, wybór utworu, gra `sidplayfp`) i moduły
  `.mod .xm .s3m .it .med …` (rodzaj, nazwy sampli, gra `openmpt123`).
- **Grafika Amigi**: obrazy IFF ILBM (też HAM i EHB), animacje IFF ANIM (ANIM5 i ANIM7) oraz TGA.
- **Obiekty 3D** (`.fbx .lwo .3ds .obj .stl .ply .gltf .dae …`): opis z pliku, obrazek przez F3D albo Exhibit
  i przycisk **Otwórz w przeglądarce 3D** (Exhibit z flatpaka działa).
- **Płaska lista (Ctrl+B)**: wszystkie pliki z folderu i podfolderów w jednej liście, bez folderów.
- **Podgląd w drugim panelu jednym kliknięciem**: Meta+klik (albo Ctrl+Alt+klik) na pliku.
- **Powiększanie w podglądzie**: na obrazkach samo kółko powiększa, a lewy albo środkowy przycisk przesuwa;
  w PDF-ach i DjVu Ctrl+kółko i środkowy przycisk. Podwójne kliknięcie wraca do dopasowania. DjVu przewija kółkiem na następną stronę jak PDF (od 1.6 płynnie, tryb Ciągły).
- **Autoodtwarzanie** muzyki i filmów: przycisk **Auto** obok Odtwórz, osobno dla dźwięku i filmów.
- **Kłódka szerokości lewego panelu** (na dole panelu ulubionych).

Poprawki: usuwanie kilku zaznaczonych plików usuwa wszystkie (wcześniej tylko pierwszy); miniatury pokazują się
tam, gdzie Dolphin je ma (też filmy przez ffmpegthumbnailer); `.ini`, `.cfg`, `.nfo`, `.log` itp. jako tekst;
panel w trybie podglądu nie ma zakładek i nie da się do niego kopiować; dwa podglądy naraz się nie otworzą.
W oknie „Plik już istnieje” są przyciski **Zastąp wszystkie / Pomiń wszystkie / Zmień nazwy wszystkich**, a w pytaniach
o kopiowanie i kosz pole **„Nie pytaj więcej”** (włączysz z powrotem w Opcjach).

## Co nowego w 1.21 (30 listopada 2026)

- Poprawka: w widoku **Ikony** nazwy plików i folderów są zawsze widoczne, także przy dużych ikonach
  (długie nazwy mieszczą się w dwóch liniach).
- Poprawka: **Ctrl+kółko** zmienia powiększenie o jeden stopień na jeden ruch kółka (wcześniej czułe myszy
  i touchpady przeskakiwały o kilka stopni).
- **Instalacja do menu KDE z dowolnego miejsca**: skrypt `zainstaluj.sh`, uruchamiacz `uruchom.sh`, skrót i ikona
  są teraz w folderze programu. Po przeniesieniu folderu wystarczy uruchomić `zainstaluj.sh` jeszcze raz.
- **Podgląd DjVu** (F3 i widok „Podgląd”): strona po stronie, przyciski poprzednia/następna strona.
- **Opróżnij kosz** pod prawym przyciskiem myszy na Koszu w lewym panelu.
- W oknie **O programie** obok wersji jest data zmian.

## Co nowego w 1.2

- **Otwieranie plików** domyślnym programem z systemu (te same powiązania co w Ustawieniach KDE), bez pytania
  „Czym otworzyć?” za każdym razem. Inny program wybierzesz z PPM → **Otwórz za pomocą**.
- **Okno kopiowania i przenoszenia**: postęp, prędkość, pozostały czas, **Pauza**, **Anuluj**.
  Gdy plik już istnieje: Zastąp / Pomiń / **Zmień nazwę** (gotowa propozycja „plik (2).txt”) / Zastąp, jeśli starszy.
- **Zmiana nazwy w liście**: kliknij nazwę już zaznaczonego pliku albo naciśnij F2. Gdy nazwa jest zajęta,
  program pyta: Zastąp / Zmień nazwę / Anuluj (2.01).
- PPM → **Utwórz nowy**: katalog, plik tekstowy, Markdown, HTML, skrypty fish/bash/Python, JSON, skrót .desktop
  i pliki z folderu Szablony.
- **Spacja** zaznacza i liczy rozmiar folderu (jak w Total Commanderze), w PPM jest **Oblicz rozmiar**.
- **Informacja o pliku pod kursorem** w pasku komunikatów (typ, rozmiar, data, prawa).
- **Nazwy dysków**: dyski bez etykiety mają nazwę „Dysk 931,5 GB” zamiast numeru. Każdy dysk możesz nazwać po swojemu
  (PPM → **Zmień nazwę (tylko w Rav Commanderze)**); system i inne programy tej nazwy nie widzą.
- **Pasek dysków**: PPM → „Pokaż wszystkie dyski” albo „Tylko root, home i pozostałe dyski”.
- **Lewy panel**: wpisy przestawiasz myszą we wszystkich sekcjach (Miejsca, własne sekcje, Zdalne, Ostatnie,
  Urządzenia, Urządzenia wymienne). Kolejność zapamiętuje tylko Rav Commander.
- **Gotowe zestawy kolorów** w Opcjach → Kolory i czcionki (Nord, Dracula, Gruvbox, granatowy commander i inne).
- Przycisk **Dolphin** otwiera folder aktywnego panelu.
- Poprawka: niebieska ramka aktywnego panelu przełącza się od razu (wcześniej nawet po kilkunastu sekundach).
- **Uruchamianie programów dwuklikiem**: programy (np. Godot), AppImage, pliki .desktop i skrypty z prawem wykonywania
  uruchamia sam Rav Commander, bez błędu KIO „wyłączono wykonywanie plików”.
- **Szybsze wchodzenie do dużych folderów**: lista pojawia się od razu, także w folderach z tysiącami plików.
  Nazwy plików są widoczne od razu, a miniatury doczytują się w tle po kolei, najpierw te widoczne na ekranie.
- **Przyciski między paskami**: przyciski z górnego paska można przeciągnąć do paska ścieżki panelu i odwrotnie.
- **Górny pasek przewija się** kółkiem myszy albo strzałkami na brzegach, gdy ikon jest więcej, niż mieści się w oknie.
- **Widok „Podgląd” w panelu** (Ctrl+4): panel pokazuje podgląd pliku spod kursora w drugim panelu.
- **Podgląd PDF** (wszystkie strony) oraz **filmów i dźwięku** (Odtwórz/Pauza, suwak – kliknięcie przeskakuje w to miejsce, wyciszenie) – w panelu i w oknie F3.
- **Archiwa jak foldery**: Enter albo dwuklik na ZIP, 7z, RAR, tar.*, ISO… otwiera archiwum w panelu. Kopiowanie
  z archiwum (F5, przeciągnięcie, schowek) pokazuje okno kopiowania z dodatkowym paskiem rozpakowywania.
- **Dyski C64 i Amigi jak foldery**: obrazy `.d64`, `.d71`, `.d81`, `.adf` i `.hdf` (OFS/FFS, partycje RDB) otwierasz
  i kopiujesz z nich pliki tak samo jak z archiwów.
- **Okno postępu przy pakowaniu i rozpakowywaniu**: pasek z procentami (także dla tar.* i zip), czas, pozostały czas, Anuluj.
- Poprawka: „..” jest zawsze pierwsze na liście, także gdy obok są foldery zaczynające się od „!”, „_” albo „-”.

## Uruchomienie

    sudo pacman -S pyside6     # raz; Qt z systemu = wygląd i ikony KDE
    sudo pacman -S 7zip zip zstd   # pakowanie: 7z, ZIP na części, tar.zst
    bash ravcommander/uruchom.sh   # albo: bash run.sh

Bez systemowego PySide6 skrypt sam utworzy środowisko w `~/.local/share/rav-commander/venv` i zainstaluje go z pip.

### Menu KDE i skrót na pulpicie

Wszystko, czego potrzeba, jest w **folderze programu** (`ravcommander`): kod, ikona, `uruchom.sh` i `zainstaluj.sh`.
Folder możesz przenieść gdziekolwiek (np. do `~/Programy`) i nazwać, jak chcesz. Potem:

    bash ~/Programy/ravcommander/zainstaluj.sh

albo w Dolphinie PPM na `zainstaluj.sh` → Uruchom. Skrypt dodaje Rav Commandera do menu KDE (Narzędzia),
na pulpit i jako `Rav Commander.desktop` w folderze programu, zawsze ze **ścieżką tam, gdzie folder teraz leży**.
Po przeniesieniu folderu uruchom `zainstaluj.sh` jeszcze raz. Menu odświeża się od razu, bez wylogowania.
`bash install-desktop.sh` w katalogu projektu robi to samo.

## Klawiszologia

| Klawisz | Funkcja |
|---|---|
| Tab | przełącz panel |
| Enter / Backspace | wejdź do folderu, otwórz plik / folder wyżej |
| Insert, Shift+strzałki, Ctrl+A | zaznaczanie |
| F3 / F4 | szybki podgląd (okno obok, F3 lub Esc zamyka) / edycja |
| Shift+F3 | uruchom plik C64 / Amigi w emulatorze (1.3) |
| Alt+↓ / Ctrl+L | historia folderów panelu / wpisz ścieżkę (1.3) |
| Ctrl+Shift+F4 | edytor hex zaznaczonego pliku; dwa pliki = porównanie (1.4) |
| Ctrl+Shift+F3 | porównaj dwa pliki w hex, różnice na czerwono, F7 = następna różnica (1.4) |
| Ctrl+Shift+K | porównaj dwa pliki tekstowe obok siebie (1.5) |
| Ctrl+Shift+W | szukacz wartości w zapisach gier (1.5) |
| Ctrl+Shift+B | sektory dyskietki .d64/.d71/.d81/.adf (1.5) |
| Shift+F2 | porównaj katalogi: kolory w panelach i pasek synchronizacji; drugi raz kończy (1.4) |
| Ctrl+Shift+D | szukaj duplikatów (1.4) |
| Ctrl+Shift+L | zrób spis folderu albo serwera (1.6) |
| Ctrl+Alt+L / Ctrl+Alt+F | porównaj spisy / szukaj we wszystkich spisach (1.7) |
| Ctrl+F lub Alt+F7 | szukaj plików (Ctrl+F od 1.7) |
| Ctrl+Alt+P / Ctrl+Alt+A / Ctrl+Alt+Spacja | odtwarzaj w tle / dodaj do playlisty / pauza (1.7) |
| Ctrl+Alt+S / Ctrl+Alt+1…9 | zapisz sesję / przełącz na sesję 1–9 (1.7) |
| Ctrl+Shift+N | serwery SFTP/FTP (1.4) |
| Ctrl+Alt+R | przeładuj wtyczki (1.4) |
| F5 / F6 | kopiuj / przenieś do drugiego panelu |
| F7 | nowy folder |
| F8 lub Delete / Shift+Delete | usuń do kosza / na zawsze (z potwierdzeniem); w Koszu Delete usuwa na zawsze (1.7) |
| Shift+F6 / F2 | zmień nazwę (okno / w liście); też kliknięcie nazwy zaznaczonego pliku |
| Spacja | zaznacz i policz rozmiar folderu |
| Alt+Shift+Enter | oblicz rozmiar zaznaczonych folderów (bez zaznaczenia: bieżącego) |
| Shift+F4 | terminal tutaj (`konsole --workdir %P -e fish`) |
| Ctrl+C / Ctrl+X / Ctrl+V | schowek plików (zgodny z Dolphinem) |
| Alt+F5 / Alt+F9 | okno pakowania / rozpakuj do drugiego panelu |
| Ctrl+F9 | pokaż/ukryj panel ulubionych |
| Ctrl+1 / Ctrl+2 / Ctrl+3 | widok szczegółów / ikon / zwarty (aktywny panel) |
| Ctrl+4 | aktywny panel staje się podglądem pliku z drugiego panelu |
| Meta+klik / Ctrl+Alt+klik | podgląd klikniętego pliku w drugim panelu (1.3) |
| Ctrl+B | płaska lista: wszystkie pliki z podfolderów (Backspace wraca) (1.3) |
| Ctrl+kółko, środkowy przycisk | w podglądzie: powiększ / przesuń; podwójne kliknięcie = dopasuj (1.3) |
| Ctrl++ / Ctrl+- / Ctrl+0, Ctrl+kółko | powiększ / pomniejsz / domyślny rozmiar ikon |
| Ctrl+H | pokaż ukryte pliki |
| Ctrl+I | filtrowanie listy plików |
| Ctrl+T / Ctrl+W | nowa / zamknij zakładkę |
| Ctrl+Tab / Ctrl+Shift+Tab | następna / poprzednia zakładka |
| Ctrl+Shift+3 / Ctrl+Shift+4 | pokaż/ukryj zakładki w lewym / prawym panelu |
| Ctrl+D | dodaj bieżący folder do Miejsc (okno „Dodaj miejsce”) |
| Ctrl+Shift+S | zapamiętaj układ |
| Ctrl+U / Alt+= / Ctrl+R | zamień panele / ten sam folder / odśwież |
| Alt+Enter | właściwości zaznaczonych plików (bez zaznaczenia: bieżącego folderu) |
| Ctrl+Shift+E | wyrównaj szerokość paneli 50/50 (też przycisk za polem ścieżki) |

Wygląd: domyślnie systemowy (KDE). Widok → „Wbudowany ciemny motyw” włącza własny ciemny motyw.
Jego kolory oraz czcionki programu i list plików zmienisz w **Ustawienia → Opcje → Kolory i czcionki**.

## Szybki podgląd (F3)

![Szybki podgląd](zrzut-podglad.png)

F3 otwiera małe okno podglądu obok głównego okna. Pokazuje plik, na którym stoi kursor w aktywnym panelu,
i zmienia się razem z nim: strzałkami w panelu przeglądasz kolejne pliki, a klawiatura zostaje w panelu.

- **Obrazy** (PNG, JPG, WebP, GIF, SVG i inne) są dopasowane do okna, na dole widać wymiary w pikselach.
- **Pliki tekstowe** (także skrypty, JSON, XML, pliki .desktop) pokazują pierwsze 512 KB.
- **Foldery** pokazują liczbę plików i folderów oraz listę nazw.
- **Pozostałe pliki** (1.4) – bez miniatury i znanego formatu – pokazują się **szesnastkowo** (hex). Przycisk **Hex**
  na dole włącza widok hex dla każdego pliku, **Edytuj hex** otwiera edytor (rozdział „Edytor hex”).
- **PDF-y** (od 1.8) mają te same dwa tryby co DjVu (opis niżej): **Ciągły** i **Strona**, przyciski ◀ ▶ i numer strony.
  Strony rysuje QtPdf (pakiet `pyside6`/`qt6-webengine`), a bez niego `pdftoppm` (pakiet `poppler`).
- **DjVu** (.djvu): pod spodem „strona 2 z 340”, przyciski ◀ ▶ i dwa tryby oglądania (1.6, program pamięta wybór):
  - **Ciągły** (domyślny): strony jedna pod drugą jak w PDF-ie, dopasowane do szerokości. Kółko przewija płynnie,
    następna strona wjeżdża od dołu pod poprzednią – nic nie mruga ani nie przeskakuje.
  - **Strona**: cała strona mieści się w oknie, a każdy ruch kółka przełącza na następną albo poprzednią stronę.
    Po powiększeniu (Ctrl+kółko) kółko przewija stronę, a na jej końcu przechodzi na kolejną.

  ![DjVu w trybie ciągłym](zrzut-djvu.png)

  Strony renderuje `ddjvu` z pakietu `djvulibre` (tego samego używa Okular, więc zwykle już jest).
  **Otwórz** uruchamia domyślny program, czyli zwykle Okular.
- **Filmy i dźwięk**: najpierw miniatura z pamięci KDE, a pod nią **Odtwórz/Pauza**, suwak, czas i wyciszenie
  (QtMultimedia, pakiet `qt6-multimedia`). Odtwarzanie zatrzymuje się przy zmianie pliku.
- **Pliki Commodore 64** (1.3) w kolorach C64:
  - `.prg` z programem w BASIC-u: listing jak po `LIST`. Kody sterujące w cudzysłowach pokazują się jak w petcat
    (`{clr}`, `{red}`, `{down}`…). Gdy za BASIC-iem jest kod maszynowy (np. `10 SYS2061`), pod listingiem
    jest jego zrzut szesnastkowy z adresami. Program w samym kodzie maszynowym: adres ładowania, „SYS…” i zrzut.
  - `.seq` i `.usr`: tekst PETSCII (RETURN = nowa linia).
  - `.d64`, `.d71`, `.d81`: katalog dyskietki jak po `LOAD"$",8` i `LIST` – nazwa dyskietki, ID, bloki, typy plików
    i `BLOCKS FREE`.
  - Format PC64 (`.p00`, `.s00`) też działa. Przycisk **abc/ABC** przełącza zestaw znaków jak Shift+C= na C64
    (duże litery z grafiką albo małe i duże litery). Z zainstalowaną czcionką „C64 Pro Mono” podgląd wygląda
    jak na prawdziwym C64.

  ![Podgląd programu C64](zrzut-c64.png)
- **Muzyka C64 i Amigi** (1.3): `.sid` pokazuje tytuł, autora, rok, zegar PAL/NTSC i model SID-a, a liczba
  przy **Odtwórz** wybiera utwór; moduły (`.mod .xm .s3m .it .med .okt …` i amigowe `mod.nazwa`) pokazują rodzaj
  i nazwy sampli. Grają zewnętrzne programy: `sudo pacman -S sidplayfp libopenmpt`.
- **Grafika Amigi** (1.3): IFF ILBM (`.iff .ilbm .lbm`, też HAM6/HAM8, EHB i 24-bit), animacje IFF ANIM
  (ANIM5 z Deluxe Paint, ANIM7) z przyciskiem Odtwórz/Stop, oraz TGA (także te, których Qt nie czyta).
- **Obiekty 3D** (1.3): `.fbx .lwo .3ds .obj .stl .ply .gltf .glb .dae .off .x …` – format, liczba punktów
  i ścian, nazwy obiektów i powierzchni. Obrazek robi w tle **F3D** (pakiet `f3d`) albo flatpak **Exhibit**
  (ma F3D w środku). **Otwórz w przeglądarce 3D** uruchamia Exhibit, F3D, MeshLab albo Blendera (co znajdzie,
  też flatpaki) – własne polecenie wpiszesz w **Opcje → Emulatory i 3D**.
- **Powiększanie** (1.3): na obrazkach (też IFF, TGA i obrazku obiektu 3D) kółko myszy powiększa w miejscu kursora,
  a przeciąganie lewym albo środkowym przyciskiem przesuwa. W PDF-ie i DjVu powiększa Ctrl+kółko (samo kółko przewija
  strony), przesuwa środkowy przycisk. Podwójne kliknięcie = dopasuj do okna. Przy filmach i muzyce przycisk **Auto** włącza autoodtwarzanie
  (osobno dla dźwięku i filmów, program pamięta wybór).
- **Inne pliki** pokazują miniaturę z pamięci miniatur KDE, jeśli Dolphin już ją zrobił, oraz rodzaj i rozmiar.
- Przyciski **Otwórz** (domyślny program), **Właściwości** i **Zamknij**. F3 albo Esc zamyka okno.
  Okno pamięta swoje położenie i rozmiar.

- **Moduły MOD** (ProTracker, SoundTracker, `mod.nazwa`, od 1.8): karta **Informacje** (tytuł, kanały, długość utworu,
  kolejność patternów, nazwy sampli – muzycy pisali tam pozdrowienia), karta **Sample** (długość, głośność, finetune,
  pętla; **Odsłuchaj** albo dwuklik, **Zapisz jako WAV…**, **Wszystkie do WAV…** – WAV 8 bit, 8287 Hz, czyli tak,
  jak Amiga gra nutę C-2) i karta **Patterny** (wybór pozycji w utworze albo numeru patternu; w każdej komórce nuta,
  numer sampla i efekt, np. `C-2 01 C20`).

  ![Sample modułu MOD](zrzut-mod.png)
- **Obrazki** (od 1.8): przycisk **Pokaz slajdów** na dole, a PPM na obrazku: **Ustaw jako tapetę na** i Pokaz slajdów.

### Widok „Podgląd” w panelu

W menu widoku panelu (przycisk „Szczegóły L/P” na górnym pasku, menu Widok albo **Ctrl+4**) jest tryb **Podgląd**.
Panel w tym trybie pokazuje to samo co okno F3, ale dla pliku spod kursora w **drugim** panelu: chodzisz strzałkami
po plikach z lewej, a z prawej widzisz obraz, tekst, PDF, film albo zawartość folderu. Panel z podglądem nie staje się
aktywny (Tab i kliknięcie zostawiają klawiaturę w panelu z plikami). Powrót: wybierz w jego menu widoku Szczegóły, Ikony albo Zwarty.

Od 1.3: **Meta+klik** na pliku (albo **Ctrl+Alt+klik**, gdyby KDE przechwytywało Meta) od razu włącza podgląd
tego pliku w drugim panelu. Taki podgląd jest „chwilowy”: kliknięcie potem w dowolny folder wyłącza go i drugi panel
wraca do poprzedniego widoku z zakładkami. Podgląd włączony ręcznie (menu widoku, Ctrl+4) zostaje mimo klikania
w foldery. Panel z podglądem chowa pasek zakładek i nie przyjmuje kopiowania ani przenoszenia
(F5/F6 i upuszczanie ostrzegają). Podgląd może być tylko jeden: włączenie go w jednym panelu zamyka okno F3
i podgląd w drugim panelu.

### Płaska lista (Ctrl+B, 1.3)

Widok → **Płaska lista** (Ctrl+B) pokazuje wszystkie pliki z bieżącego folderu i jego podfolderów w jednej liście,
bez folderów (jak „Branch view” w Total Commanderze). Kolumny: Nazwa, Folder (względny), Rozmiar, Zmodyfikowany,
sortowanie kliknięciem w nagłówek. Spis robi się w tle, na dole widać liczbę plików i łączny rozmiar.
Zaznaczone pliki kopiujesz F5, przenosisz F6, usuwasz F8. Enter otwiera plik, Backspace albo Ctrl+B wraca.

![Podgląd w panelu](zrzut-podglad-panel.png)

## Właściwości

Okno właściwości (to samo co w Dolphinie, a bez KDE proste okno z rozmiarem, właścicielem i uprawnieniami) otworzysz:
- z menu pod prawym przyciskiem myszy na plikach i folderach (pozycja **Właściwości** na dole menu;
  bez zaznaczenia pokazuje bieżący folder) albo skrótem **Alt+Enter**,
- prawym przyciskiem na dysku w pasku dysków (tam też „Otwórz w drugim panelu”),
- prawym przyciskiem na zakładce (**Właściwości folderu**),
- prawym przyciskiem na wpisie w lewym panelu,
- przyciskiem w oknie szybkiego podglądu.

## Przeciąganie myszą i menu kontekstowe

- Przeciągnij pliki do drugiego panelu, żeby je **skopiować**. Z wciśniętym **Shift** zostaną **przeniesione**.
- Upuszczenie na folder wrzuca pliki do tego folderu, a upuszczenie na „..” do folderu wyżej.
  Działa też przeciąganie z i do Dolphina.
- Prawy przycisk myszy otwiera menu z funkcjami z przycisków na dole. Pozycja „Dostosuj to menu…”
  prowadzi do Opcji.

## Otwieranie plików i „Otwórz za pomocą”

- **Programy i skrypty**: plik programu (np. `Godot_v4…x86_64`), AppImage i plik `.desktop` uruchamiają się od razu.
  Gdy program nie ma prawa wykonywania, Rav Commander zapyta, czy je nadać. Skrypt z prawem wykonywania
  (fish, bash, Python…) daje wybór: **Uruchom**, **Uruchom w terminalu** (Konsole zostaje otwarta), **Otwórz** (w edytorze) albo Anuluj.
- **Enter** albo dwuklik otwiera plik programem domyślnym z systemu. Program czyta te same ustawienia
  co KDE (`~/.config/mimeapps.list`, Ustawienia systemowe → Aplikacje → Powiązania plików).
  Jeśli dla danego typu nic nie ustawiono, plik idzie do `kde-open` / `xdg-open`, tak jak w Dolphinie.
- PPM → **Otwórz za pomocą** pokazuje programy dla tego typu pliku (domyślny pierwszy) i **Inny program…**.
- **Inny program…** to lista wszystkich programów z wyszukiwarką. Pole **„Zawsze otwieraj pliki … tym programem”**
  zapisuje wybór w systemie, więc kolejne otwarcia (także w Dolphinie) od razu użyją tego programu.

## Kopiowanie i przenoszenie

F5/F6, przeciąganie i Ctrl+V otwierają okno postępu. Kopiowanie idzie w tle, więc możesz dalej pracować.
Okno pokazuje bieżący plik, postęp całości, liczbę plików, prędkość (MB/s) i pozostały czas.
**Pauza** wstrzymuje, **Anuluj** przerywa i usuwa niedokończony plik. Krótkie operacje kończą się, zanim okno się pokaże.
Od 2.0 pliki od 16 MB są zapisywane na dysk porcjami po 32 MB, więc pasek pokazuje prawdziwy postęp, a nie tylko
zapis do pamięci (przy pendrive'ach okno nie stoi już minutami na 100%).

Gdy plik o tej nazwie już istnieje, okno pyta (rozmiar i data obu plików, który jest nowszy):
**Zastąp**, **Pomiń**, **Zmień nazwę** (propozycja „nazwa (2).ext”, do poprawienia), **Zastąp, jeśli starszy** albo **Anuluj**.
Od 1.3 są też przyciski **Zastąp wszystkie**, **Pomiń wszystkie** i **Zmień nazwy wszystkich**, a w oknie kopiowania
lista „Gdy plik istnieje” ustawia to z góry (pytaj / zastąp / pomiń / zmień nazwę / zastąp starsze). Kopia w tym samym folderze (oba panele pokazują ten sam folder) dostaje nazwę „plik (2)” – od 1.7 program najpierw o to pyta.
Przenoszenie na tym samym dysku jest natychmiastowe (zmiana nazwy). Bez „Ostrzegaj przed nadpisaniem” w Opcjach pliki są zastępowane bez pytania.

![Okno kopiowania](zrzut-kopiowanie.png)

![Plik już istnieje](zrzut-konflikt.png)

## Tworzenie nowych plików

PPM → **Utwórz nowy** (też menu Plik): Katalog, Plik tekstowy, Pusty plik, Dokument Markdown, Strona HTML,
Skrypt fish, Skrypt bash, Skrypt Python (skrypty od razu wykonywalne), Plik JSON, Skrót do programu (.desktop).
Jeśli masz folder **Szablony** (`~/Szablony`), jego pliki pojawią się w podmenu **Z szablonu**.
Nowy element od razu staje na swoim miejscu wg sortowania (2.0; Opcje → Operacje na plikach pozwala to wyłączyć –
wtedy zostaje na dole listy).

## Rozmiar folderów i informacja pod kursorem

- **Spacja** na folderze zaznacza go i liczy jego rozmiar w tle. Wynik pojawia się w kolumnie Rozmiar,
  w pasku pod panelem i w pasku komunikatów (z liczbą plików i folderów). PPM → **Oblicz rozmiar** liczy wszystkie zaznaczone foldery.
- Gdy kursor myszy stoi nad plikiem, pasek komunikatów pokazuje: nazwę, typ, rozmiar, datę zmiany i prawa dostępu.
  Dla folderu tylko „katalog” (bez liczenia rozmiaru, żeby nie męczyć dysku). Wyłączysz to w Opcjach → Wygląd i terminal.

## Pakowanie i rozpakowywanie

W menu pod prawym przyciskiem myszy są dwie pozycje. Archiwum powstaje w folderze, w którym klikasz.

- **Spakuj tutaj**: od razu, bez pytań, do ZIP, 7z albo tar.gz. Jeden plik lub folder daje archiwum
  z jego nazwą, a kilka zaznaczonych daje nazwę bieżącego folderu. Gdy taka nazwa już jest, dostaje „(2)”.
- **Spakuj i podziel tutaj…**:
  - **ZIP po 9 MB (Discord)**: standardowy ZIP na części (`.z01`, `.z02`, …, `.zip`).
  - **ZIP po 4 GB (FAT32)**: części po 4 GiB − 1 bajt, czyli największy plik, jaki zmieści FAT32.
  - **Własne ustawienia…**: otwiera okno pakowania.

![Menu pakowania](zrzut-menu-pakowania.png)

Okno pakowania (też Alt+F5 albo przycisk „Spakuj…” na dole) ma:

- **Katalog** (bieżący, przycisk „Drugi panel” albo wybór), **nazwę** i **rodzaj**: 7z, ZIP, tar.gz,
  tar.xz (mocna kompresja), tar.zst (bardzo szybki).
- **Kompresję** suwakiem, od „Bez kompresji” do „Maksymalnej”.
- **Hasło** (z powtórzeniem). ZIP jest szyfrowany AES-256, a 7z może szyfrować też nazwy plików,
  więc bez hasła nie widać nawet, co jest w środku. tar nie obsługuje haseł.
- **Archiwum wieloczęściowe**: 9 MB Discord, 25 MB e-mail, 100 MB, 700 MB CD, 4 GB FAT32, 4,7 GB DVD
  albo własny rozmiar. Okno podpowiada, na ile części mniej więcej wyjdzie.
- **Dodatkowe**:
  - archiwum **samorozpakowujące** dla Linuksa (`.run`, uruchamia się bez żadnego programu;
    `./plik.run -o/cel` rozpakuje gdzie indziej); wersja dla Windows (`.exe`) pojawi się, jeśli system ma moduł `7z.sfx`;
  - **sprawdzenie archiwum** po spakowaniu (domyślnie włączone);
  - **każdy zaznaczony element do osobnego archiwum**;
  - **dzisiejsza data w nazwie**, np. `projekt_2026-11-29`;
  - **pomijanie plików** wg wzorców, np. `*.tmp .git node_modules __pycache__`;
  - **przeniesienie oryginałów do kosza** po udanym spakowaniu.
- Ostatnie ustawienia okna są zapamiętywane.

Postęp widać w osobnym okienku (jak przy kopiowaniu): nazwa zadania, pasek z procentami, czas, który upłynął,
i szacowany pozostały czas. Procenty są dla 7z, ZIP i tar.* (pakowanie i rozpakowywanie). Okienko nie blokuje
programu, możesz dalej pracować. **Anuluj** przerywa pakowanie i usuwa niedokończone pliki.

**Rozpakuj** (Alt+F9) rozpakowuje do drugiego panelu: ZIP, 7z, RAR, tar.*, części (`.7z.001`, `.zip` + `.z01`,
`.tar.xz.000`) i archiwa z hasłem (program o nie zapyta). Gdy w archiwum jest jeden folder,
nie powstaje podwójny folder.

![Okno pakowania](zrzut-pakowanie.png)

### Archiwa jak foldery

**Enter** albo **dwuklik** na archiwum (ZIP, 7z, RAR, tar, tar.gz/bz2/xz/zst, ISO, JAR, CBZ/CBR, EPUB…)
otwiera je w panelu jak zwykły folder. Pasek ścieżki pokazuje np. `/home/ja/Pobrane/zdjecia.zip/wakacje`,
taką ścieżkę możesz też wpisać ręcznie. Wyjście z archiwum: „..”, Backspace albo przycisk „w górę”.
Działa sortowanie, filtr, rozmiary folderów (spacja) i informacja o pliku pod kursorem.

- **Kopiowanie z archiwum** (F5, przeciągnięcie do drugiego panelu, Ctrl+C → Ctrl+V): program najpierw
  wypakowuje zaznaczone pliki i foldery, potem je kopiuje. Okno kopiowania ma wtedy dodatkowy pasek
  **Rozpakowywanie**. Pauza i Anuluj działają także w trakcie rozpakowywania. F6 (Przenieś) z archiwum kopiuje
  (a z ZIP/7z do obrazu dyskietki – przenosi).
- **Otwieranie pliku** z archiwum (dwuklik, Otwórz za pomocą) i **podgląd F3** wypakowują ten jeden plik do
  pamięci podręcznej i otwierają kopię. Zmiany w niej nie wracają do archiwum.
- **ZIP i 7z** (także .cbz, .cb7, .jar) można od 1.4 zmieniać jak folder: **F5/F6/przeciągnięcie** do archiwum
  dodaje pliki i foldery (te same nazwy zastępuje – program wcześniej powie które), **F8** usuwa z archiwum
  (bez kosza), **F7** robi w nim folder. Zapisuje program 7z, który najpierw tworzy nowe archiwum obok
  i dopiero na końcu podmienia stare, więc przerwanie (Anuluj) niczego nie psuje. Pytanie przed zapisem
  wyłączysz w Opcje → Operacje na plikach. Archiwów zaszyfrowanych hasłem nie zmieniam.
- Pozostałe archiwa (RAR, tar.*, ISO…) są **tylko do odczytu**: usuwanie, zmiana nazwy, tworzenie plików
  i kopiowanie do nich kończą się komunikatem. Zmiana nazwy w ZIP/7z też jeszcze nie działa.
- Archiwa z hasłem: program zapyta o nie raz (przy otwieraniu albo przy pierwszym kopiowaniu) i pamięta je
  do zamknięcia programu. Haseł nie zapisuje na dysku.
- Pliki z archiwum widzi tylko Rav Commander. Żeby przenieść je do innego programu (np. Dolphina), najpierw
  skopiuj je do zwykłego folderu.
- Do ZIP, 7z, RAR i ISO potrzebny jest program 7z (`sudo pacman -S 7zip`), do tar.zst program zstd.
- Wyłączysz to w Opcjach → Wygląd i terminal („Wchodź do archiwów…”). Wtedy dwuklik otwiera archiwum
  domyślnym programem (np. Ark).

![Kopiowanie z archiwum](zrzut-kopiowanie-z-archiwum.png)

### Obrazy dysków C64 i Amigi

Tak samo jak do archiwów wchodzisz do obrazów dysków starych komputerów (tylko do odczytu, bez dodatkowych programów):

- **C64**: `.d64` (1541, też 40 ścieżek i z bajtami błędów), `.d71` (1571), `.d81` (1581). Pliki mają
  rozszerzenie typu: `GRA.prg`, `NOTATKI.seq`, `.usr`, `.rel`, więc od razu otworzysz je emulatorem (np. VICE).
  Nazwy z PETSCII są zamieniane na zwykłe litery, a gdy na dyskietce są dwa pliki o tej samej nazwie, drugi
  dostaje „(2)”.
- **Amiga**: dyskietki `.adf` (DD i HD) oraz dyski twarde `.hdf`, z systemem plików **OFS i FFS** (wszystkie
  odmiany DOS\0–DOS\7). Dysk z tablicą partycji RDB pokazuje każdą partycję jako folder (DH0, DH1…).
  Daty plików są prawdziwe, z dysku Amigi.
- Partycje **PFS3** (także PFS2 i PDS) i **SFS** (Smart File System) działają od 1.3 tak samo jak OFS/FFS.
- Partycje z **Macintosha (HFS)**, np. dla emulatorów Emplant, ShapeShifter czy Fusion, też otwierasz jak folder (1.3).
  Plik Maca ma dwie części: dane widać pod jego nazwą, a zasoby (resource fork, w nich są np. całe programy)
  jako osobny plik `nazwa.rsrc`.
  Inne systemy plików (np. ext2 na Amidze) są widoczne jako pusty folder z dopiskiem „nieobsługiwany”.
- Od 1.4 na dyskietki `.adf` i `.d64` (oraz – po wyraźnym potwierdzeniu – na dyski `.hdf`) można też
  zapisywać, patrz niżej „Zapis na obrazy dysków”. Pozostałe obrazy (.d71, .d81, PFS3, SFS, HFS) są tylko do odczytu.

### Inne retro formaty jak foldery (1.4)

- **Amiga .lha/.lzh** – przez 7-Zip, jak zwykłe archiwum.
- **Amiga .lzx** – spis plików bez dodatkowych programów, wypakowanie programem `unlzx` (`yay -S unlzx`).
- **Amiga .dms** – zamieniane na .adf programem `undms` (`yay -S undms`; pakietu `xdms` nie ma w AUR, ale jeśli masz go z innego źródła, też zadziała), dalej jak zwykła dyskietka.
  Gdy programu brak, Rav Commander mówi, co doinstalować.
- **Atari ST** `.st` i `.msa` – dyskietki z FAT12, foldery i pliki jak na Atari.
- **ZX Spectrum** `.tap` i `.tzx` – każdy plik z taśmy osobno: `NAZWA.bas` (program BASIC),
  `NAZWA @16384.code` (kod z adresem ładowania), `.dat` (tablice), bloki bez nagłówka jako `blok_NN.bin`.
- **Dyskietki i dyski Maca** (HFS): `.dsk .image .img .hfv .dc42` (też Disk Copy 4.2).
- **MacBinary**: w **Opcje → Emulatory i 3D** jest pole „Pliki Maca jako MacBinary (.bin)”. Włączone –
  plik Maca z zasobami widać jako jeden plik `nazwa.bin` (dane + zasoby + typ i twórca), który rozumieją
  emulatory Maca (Basilisk II, SheepShaver) i programy typu StuffIt. Wyłączone – jak w 1.3 (`nazwa` + `nazwa.rsrc`).

### Obrazy płyt CD/DVD jak foldery (1.41)

Enter albo dwuklik na obrazie płyty otwiera go jak folder – bez montowania i bez dodatkowych programów
(Rav Commander sam czyta system plików ISO 9660):

- **.iso** – także stare obrazy z „surowymi” sektorami 2352 B,
- **.bin + .cue** – otwierasz albo `.cue`, albo sam `.bin` (np. obrazy z Alcohola, CDRWin, IsoBustera);
  ścieżka do .bin zapisana w .cue (np. `C:\CD_IMAGES\…`) nie przeszkadza – program szuka pliku obok,
- **.img** (CloneCD), **.mdf** (Alcohol), **.nrg** (Nero), **.toast**, **.cdr**,
- długie nazwy z płyt linuksowych (Rock Ridge) i windowsowych (Joliet) z polskimi literami.

Płyty **Amigi** (CDTV, CD32, Aminet, CDPD, Amiga Tools, Scena PL…) działają – to zwykłe ISO 9660.
Kopiowanie z płyty (F5) i podgląd F3 działają jak w archiwach; obraz płyty jest tylko do odczytu.
Płyty z samym UDF (niektóre DVD) program otwiera przez 7-Zip, jeśli jest zainstalowany (`sudo pacman -S 7zip`).
Ścieżki audio na płytach mieszanych są pomijane – widać tylko część z danymi.

### Ikony Amigi i dźwięki 8SVX (1.4)

- Pliki `.info` (ikony Workbencha) mają prawdziwą miniaturę: klasyczne ikony 1.x/2.x/3.x, GlowIcons (OS 3.5+)
  i ikony PNG z OS4/AROS (przy NewIcons widać ich zwykły, klasyczny obrazek). F3 pokazuje ikonę w dwóch stanach (zwykła i kliknięta),
  typ ikony, domyślne narzędzie i ToolTypes.
- Dźwięki **IFF 8SVX** (próbki z Amigi) grają w podglądzie F3 jak zwykłe pliki dźwiękowe (też skompresowane Fibonacci).

### Zapis na obrazy dysków (1.4)

Do dyskietki `.adf` (Amiga, OFS i FFS, DD i HD) i `.d64` (C64) wchodzisz jak do folderu i:

- **F5 / F6 / przeciągnięcie** – wrzuca pliki i foldery (na C64 bez folderów – pliki trafiają na dyskietkę;
  rozszerzenia `.prg .seq .usr` wybierają typ pliku, nazwy zamieniane na duże litery do 16 znaków),
- **F8** – usuwa z obrazu (na obrazie nie ma kosza, dlatego zawsze pytam),
- **F7** – nowy folder (tylko Amiga).

Przed zapisem program sprawdza wolne miejsce i mówi, które pliki zostaną zastąpione.
Każda zmiana `.adf`/`.d64` zaczyna się od kopii zapasowej w `~/.cache/rav-commander/kopie-obrazow`
(zostaje 30 ostatnich), a przy błędzie dyskietka `.adf` jest od razu przywracana.
Pytanie przed zapisem na dyskietkę można wyłączyć („Nie pytaj więcej” albo Opcje → Operacje na plikach).

**Dyski twarde `.hdf`** (też z partycjami RDB – wtedy wchodzisz do partycji DH0, DH1…) zapisuję tylko po
osobnym ostrzeżeniu, za każdym razem, i bez kopii zapasowej (te obrazy bywają bardzo duże) – ważny dysk
skopiuj wcześniej sam. Zapis działa na partycjach OFS/FFS; PFS3, SFS i HFS są tylko do odczytu.

**Nowa pusta dyskietka**: Plik → Utwórz nowy → **Dyskietka Amigi / C64…** (albo akcja „Nowa dyskietka”
do przypisania na przycisk). Do wyboru: Amiga DD FFS, Amiga DD OFS (Kickstart 1.x), Amiga HD, C64 1541.
Program pamięta ostatni wybór.

### Sektory dyskietki (Ctrl+Shift+B, 1.5)

![Sektory dyskietki](zrzut-sektory.png)

Zaznacz obraz **.d64 / .d71 / .d81 / .adf** i naciśnij **Ctrl+Shift+B** (albo PPM → Sektory dyskietki, Narzędzia).

- Po lewej **mapa dysku**: jeden kwadracik to jeden sektor. Na C64 wiersz = ścieżka (1–35), na Amidze wiersz =
  cylinder.głowica (11 sektorów po 512 B, na dyskietkach HD 22). Kolory: wolny, zajęty przez plik, katalog,
  BAM / blok główny / mapa bitowa, bootblock; fioletowy – zajęty, ale nie należy do żadnego pliku (np. gra z własnym
  loaderem), żółty – używany przez plik, a w BAM wolny (uszkodzony dysk). Podpowiedź nad kwadracikiem mówi, co to za sektor.
- **Pliki** pod mapą: wybrany plik ma obrysowane swoje sektory.
- Po prawej bajty wybranego sektora (podświetlone w hex) i opis: ścieżka/sektor albo numer bloku, właściciel, łącznik do
  następnego sektora. **◀ ▶** (Alt+←/→) – poprzedni / następny sektor, **Łańcuch ▶** (Alt+L) – idź za łącznikiem pliku
  (C64: bajty 0–1 sektora, Amiga OFS: następny blok danych), **Idź do…** (Ctrl+G) – `18/1` albo numer bloku, np. `880`.
- **Edycja** nadpisuje bajty w obrazie, **Zapisz** (Ctrl+S) zapisuje z kopią `.bak`. Po zapisie mapa i lista plików
  odświeżają się same (1.6).
- **Sumy kontrolne Amigi** (1.6): w opisie bloku jest „suma kontrolna OK” albo na czerwono „ZŁA (jest …, powinno być …)”.
  Dotyczy to bootblocka dyskietki startowej, bloku głównego, katalogów, nagłówków plików, list bloków, mapy bitowej
  i bloków danych OFS. **Popraw sumy kontrolne** przelicza wszystkie złe sumy, a potem trzeba je zapisać przez Ctrl+S.
  Bootblock bez kodu startowego jest pomijany, bo poprawienie jego sumy kazałoby Amidze uruchomić same zera.

### Uruchom w emulatorze (1.3)

Na pliku C64 albo Amigi kliknij prawym przyciskiem myszy → **Uruchom w emulatorze** (albo **Shift+F3**):

- C64 (`.d64 .d71 .d81 .g64 .prg .t64 .tap .crt .p00`): **VICE**, polecenie `x64sc -autostart plik`.
- Amiga: domyślnie **Amiberry** (wybór na górze zakładki **Opcje → Emulatory i 3D**, druga możliwość to FS-UAE).
  - dyskietki (`.adf .adz .dms .ipf`): model A500, kilka zaznaczonych dyskietek trafia do stacji DF0–DF3;
  - dyski (`.hdf`): jako DH0, model A1200;
  - gry WHDLoad (`.lha`): `amiberry --autoload` (tylko Amiberry; puste polecenie wyłącza to dla `.lha`).
- Plik z wnętrza archiwum albo obrazu dyskietki jest najpierw wypakowywany.
- Polecenia i modele Amigi zmienisz w tej samej zakładce (`%f` = plik, `%m` = model,
  `%F` = wszystkie zaznaczone dyskietki).
- Instalacja: `sudo pacman -S vice`, `yay -S amiberry` (albo `sudo pacman -S fs-uae`).
  Kickstarty: Amiberry szuka ich w swoim folderze `kickstarts`; bez nich startuje wbudowany AROS.

## Pasek nawigacji panelu

**Okruszki** (1.3): ścieżka jest pokazana jako przyciski folderów, jak w Dolphinie. Kliknięcie folderu przechodzi
do niego, środkowy przycisk myszy otwiera go w nowej zakładce, a strzałka **›** za folderem rozwija listę jego
podfolderów. Katalog domowy jest jednym przyciskiem „⌂”. Gdy ścieżka się nie mieści, początkowe foldery chowają
się pod **«**. Kliknięcie w puste miejsce paska albo **Ctrl+L** zamienia okruszki w pole do wpisania ścieżki
(Enter przechodzi, Esc wraca). Widok → „Ścieżka jako okruszki” wyłącza okruszki na stałe.

![Okruszki w pasku ścieżki](zrzut-okruszki.png)

**Historia folderów** (1.3): **Alt+↓** w liście plików albo przycisk **▾** na końcu paska ścieżki pokazuje
foldery, w których był ten panel (najnowsze na górze), a pod nimi ostatnie miejsca z całego programu.

Przyciski Wstecz, Dalej, W górę, Dom i 50/50 w każdym panelu możesz przestawiać myszą: chwyć przycisk i upuść go przed polem ścieżki albo za nim. Każdy panel ma własny układ, który zapisuje się od razu. Domyślnie przycisk 50/50 stoi przy środkowej krawędzi, czyli w lewym panelu na końcu paska, a w prawym na początku.

## Kolumny listy plików

Krawędź między kolumnami (Nazwa, Rozmiar, Typ, Zmodyfikowany) przesuwa się razem z kursorem. Zmienia się tylko kolumna obok, a wszystkie kolumny zawsze mieszczą się w panelu. Przy zmianie szerokości okna kolumny zachowują swoje proporcje.

## Górny pasek (programy i przełączniki widoku)

- **Przestawianie**: chwyć dowolny przycisk albo separator i upuść go w innym miejscu paska. Niebieska kreska pokazuje, gdzie trafi.
- **Między paskami**: przycisk z górnego paska (program, przełącznik, separator, przycisk widoku) możesz upuścić
  w pasku ścieżki lewego albo prawego panelu, a przyciski z paska ścieżki (Wstecz, Dalej, W górę, Dom, 50/50) na górnym pasku.
  Przycisk nawigacji na górnym pasku działa na aktywny panel. Pole ścieżki zostaje zawsze w panelu,
  a ten sam przycisk nie może być dwa razy w jednym pasku. Układ wszystkich pasków zapisuje się od razu.
- **Przewijanie**: gdy ikon jest więcej, niż mieści się w oknie, na brzegach paska pojawiają się strzałki ◀ ▶
  (przytrzymaj, żeby przewijać), a nad paskiem działa kółko myszy. Pasek ścieżki się nie przewija.
- **Separator**: kliknij prawym przyciskiem myszy w miejscu, gdzie ma się pojawić, i wybierz „Dodaj separator w tym miejscu”. Separator usuniesz tak samo, wybierając „Usuń ten separator”.
- W tym samym menu dodasz lub usuniesz ulubiony program albo przywrócisz domyślny układ paska.
- **Dodaj ulubiony program** (przycisk „Dodaj” albo menu, 2.0): lista programów z menu KDE z polem szukania.
  Programy z terminala (np. htop) dostają `konsole -e`. Przycisk **Z pliku…** wybiera dowolny plik z dysku.
  Możesz też przeciągnąć z panelu plik wykonywalny albo skrót `.desktop` w wybrane miejsce górnego paska.
- Układ zapisuje się od razu.
- **Upuszczanie plików na program**: po włączeniu w Opcjach (Wygląd i terminal → „Upuszczenie plików na ulubiony
  program…”) przeciągnij pliki z panelu albo z Dolphina na przycisk programu, a program otworzy je od razu.
  Domyślnie wyłączone. W poleceniu programu możesz wskazać miejsce plików: `%F`/`%U` (wszystkie) albo `%f`/`%u` (pierwszy).
  Bez tego pliki trafiają na koniec polecenia, np. `kate plik1 plik2`.
- W poleceniu programu `%P` oznacza folder aktywnego panelu, a `%O` folder drugiego panelu.
  Domyślny przycisk **Dolphin** ma polecenie `dolphin %P`, więc otwiera się tam, gdzie jesteś
  (starsze ustawienia z samym `dolphin` są poprawiane automatycznie).

## Lewy panel (Miejsca, Zdalne, Ostatnie, Urządzenia)

Od 1.3 na dole panelu jest **kłódka**: zamknięta blokuje szerokość lewego panelu (przy zmianie rozmiaru okna
i przeciąganiu krawędzi zostaje taka sama), otwarta pozwala ją zmieniać. Program pamięta jej stan.

- **Miejsca** to te same wpisy co w Dolphinie, bo program czyta plik KDE `~/.local/share/user-places.xbel`.
  Zmiany zrobione w Dolphinie widać tutaj i odwrotnie.
- **Zdalne → Sieć** otwiera się w aktywnym panelu (adres `remote:/`). Widać tam:
  - zamontowane udziały (SMB, NFS, SSHFS, GVFS);
  - komputery znalezione w sieci (SMB, SFTP, WebDAV przez Avahi);
  - pozycję „Dodaj folder sieciowy…”.

  Kliknięty komputer albo udział jest montowany przez **kio-fuse**, tak jak w Dolphinie, z oknem logowania KDE, albo przez gio.
  Otwiera się jak zwykły folder, więc kopiowanie, pakowanie i reszta działają normalnie.
  Adres `smb://serwer/udział` można też wpisać w pasek ścieżki. Pod PPM na Sieci są karty
  (aktywna/nieaktywna) i „Otwórz w Dolphinie”. Potrzebne pakiety: `sudo pacman -S kio-fuse avahi`.
- **Kosz**: PPM → **Opróżnij kosz** (z pytaniem, tego nie da się cofnąć). Działa jak w Dolphinie (`ktrash6`),
  więc ikona kosza w KDE też robi się pusta.
- **Ostatnie pliki / Ostatnie miejsca**: kliknięcie pokazuje listę. Wybrany plik zostaje zaznaczony w swoim folderze.
  Lista pochodzi z historii KDE i z folderów odwiedzonych w Rav Commanderze.
- **Urządzenia wymienne** (pendrive, karty, dyski USB) mają pasek zajętości i przycisk **⏏**,
  który bezpiecznie odłącza nośnik: odmontowuje go i wyłącza. Jeśli któryś panel jest na tym nośniku, wraca do katalogu domowego.
  Kliknięcie niezamontowanego nośnika montuje go i otwiera.
- **Własne sekcje**: PPM na pustym miejscu panelu → **Nowa sekcja…** (np. Projekty, Praca, Gry).
  Na nazwie własnej sekcji: Dodaj miejsce do tej sekcji, Zmień nazwę, Przesuń wyżej/niżej, **Usuń sekcję**.
  Usuwać można tylko sekcje dodane przez siebie, a standardowe (Miejsca, Zdalne, Ostatnie, Urządzenia) zostają zawsze.
  Wpisy w nich można edytować i usuwać jak zwykłe miejsca; są zapisane tylko w Rav Commanderze.
- **Kolejność wpisów** w Miejscach i we własnych sekcjach zmienisz, przeciągając wpis myszą w górę lub w dół
  (w obrębie tej samej sekcji). Kolejność Miejsc jest zapamiętana tylko w Rav Commanderze, Dolphin jej nie zmienia.
- **Własna nazwa dysku**: PPM na dysku (w lewym panelu albo w pasku dysków) → **Zmień nazwę (tylko w Rav Commanderze)…**.
  Nazwa jest zapisana w `config.json` (po UUID, więc zostaje po przepięciu dysku), system jej nie widzi.
  Puste pole przywraca nazwę systemową. Dyski bez etykiety, które udisks montuje w folderze o nazwie z numerem,
  dostają nazwę jak w Dolphinie, np. „Dysk 931,5 GB”.
- **Nazwy dysków** są wszędzie takie same (lewy panel, paski dysków nad panelami, nośniki wymienne).
  W menu **Widok → Nazwy dysków** wybierasz: **Nazwa** (etykieta systemu plików albo nazwa partycji, np. MULTIMEDIA),
  **Ścieżka montowania** (/run/media/…), **Urządzenie** (sda1, nvme0n1p2) albo **Numer (UUID)**.
- **Urządzenia**: pod PPM można wybrać **Widok pełny** (wszystkie zamontowane systemy plików)
  albo **Widok skrócony** (root i pozostałe dyski, bez podwolumenów btrfs Garudy i katalogów systemowych
  jak /home, /var/cache, /boot/efi).
- PPM na dysku i na nośniku wymiennym ma na dole **Zmień w Menedżerze partycji**, **Zmień w GParted**
  (otwierają cały dysk; gdy programu brak, pozycja podpowiada `sudo pacman -S …`) i **Odepnij** (odmontowanie;
  niedostępne dla roota i katalogów systemowych).
- **Prawy przycisk myszy**:
  - na pustym miejscu albo na nagłówku: **Dodaj miejsce…**;
  - na wpisie: **Otwórz w nowej karcie**, **Otwórz w nowej karcie (nieaktywne okno)** (karta w drugim panelu,
    a Ty zostajesz tam, gdzie jesteś), **Właściwości** (okno właściwości KDE, jak w Dolphinie),
    **Edytuj…** (etykieta, ścieżka, ikona i „Tylko dla tego programu”) oraz Usuń wpis
    (wpisy systemowe KDE można tylko ukryć) i Pokaż ukryte wpisy.
- Okno **Dodaj miejsce** ma etykietę, folder, ikonę (kliknij ikonę, żeby wybrać inną) i pole
  **Tylko dla tego programu (Rav Commander)**. Bez zaznaczenia wpis jest globalny: trafia do Dolphina
  i do okien otwierania plików KDE. Z zaznaczeniem zostaje tylko w Rav Commanderze.
  Przed pierwszą zmianą program robi kopię pliku KDE (`user-places.xbel.rc-backup`).

![Dodaj miejsce](zrzut-dodaj-miejsce.png)

## Widok i sortowanie (jak w Dolphinie)

Na górnym pasku są dwa przyciski widoku: **L** dla lewego panelu i **P** dla prawego. Napis pokazuje
wybrany widok, np. „Szczegóły L” albo „Ikony P”. Kliknięcie rozwija menu:

- **Ikony / Zwarty / Szczegóły**. Zwarty to małe ikony ułożone w kolumnach, dużo plików na raz.
  W widoku **Ikony** obrazy pokazują **miniatury** (wczytywane w tle, okno nie zamarza). Filmy, PDF-y i inne pliki
  dostają miniaturę z pamięci miniatur KDE (`~/.cache/thumbnails`), jeśli Dolphin już ją zrobił.
  Miniatury wyłączysz w Opcjach (Wygląd i terminal).
- **Powiększenie**: przyciski − ◯ +. Działa też Ctrl+kółko myszy na liście. Każdy widok pamięta swój rozmiar.
- **Uszereguj według**: Nazwa, Rozmiar, Ostatnio zmieniany, Rodzaj, potem A-Z / Z-A,
  **Najpierw katalogi** i **Pliki ukryte jako ostatnie**. Nazwy są sortowane po ludzku: `plik2` przed `plik10`,
  bez rozróżniania wielkich liter. „..” jest zawsze na górze.
- **Pokaż ukryte pliki** i **Przywróć domyślne**.

Kliknięcie nagłówka kolumny w widoku szczegółów też zmienia sortowanie, a menu to pokazuje.
Krótka wersja **Uszereguj według** (Nazwa / Rozmiar / Ostatnio zmieniany, A-Z / Z-A, Najpierw katalogi)
jest pod prawym przyciskiem myszy i działa na panel, w którym klikasz. Widok, powiększenie i sortowanie każdego panelu
zapisują się od razu.

![Menu widoku](zrzut-menu-widoku.png)

![Miniatury w widoku ikon](zrzut-miniatury.png)

## Pasek dysków

Jeśli dyski nie mieszczą się w pasku nad panelem, przewiniesz go **kółkiem myszy**, gdy kursor jest nad paskiem, albo **chwytając go myszą** i przesuwając w lewo lub w prawo. Zwykłe kliknięcie nadal otwiera dysk.

PPM na dysku w pasku: Otwórz, Otwórz w drugim panelu, **Zmień nazwę (tylko w Rav Commanderze)…**, wybór
**Pokaż wszystkie dyski** albo **Tylko root, home i pozostałe dyski** (bez podwolumenów btrfs i katalogów systemowych;
to samo w Widok → Nazwy dysków → Pasek dysków pokazuje) oraz Właściwości. Kliknięcie w dowolne miejsce panelu
(pasek dysków, ścieżka, zakładki) od razu robi go aktywnym.

Przyciski **Dyski L** i **Dyski P** na górnym pasku (oraz Ctrl+Shift+1 i Ctrl+Shift+2) chowają i pokazują pasek dysków osobno w lewym i prawym panelu. Ustawienie zostaje zapamiętane.

## Przyciski na dole

- **Liczba rzędów**: chwyć myszą pasek z kropkami nad przyciskami i przeciągnij w górę, żeby dodać rzędy, albo w dół, żeby je schować. Można mieć od 2 do 6 rzędów po 7 przycisków.
- **Zamiana miejscami**: chwyć przycisk i upuść go na inny albo na puste miejsce.
- **Prawy przycisk myszy** na przycisku (także pustym) pozwala:
  - przypisać wbudowaną funkcję (lista wszystkich funkcji programu),
  - ustawić **własne polecenie lub skrypt** w oknie tekstowym (wykonywany przez fish). Zmienne:
    `%P` to folder aktywnego panelu, `%O` folder drugiego panelu, `%F` zaznaczone pliki, a `%N` nazwa pierwszego z nich.
    Opcja „Uruchom w terminalu” otwiera Konsole z wynikiem.
  - wyczyścić przycisk albo przywrócić domyślny układ.
- Układ i liczba rzędów zapisują się od razu.

Przykład własnego polecenia, które zamienia zaznaczone pliki WAV na MP3 w drugim panelu:

    for f in %F
        ffmpeg -i $f %O/(path change-extension mp3 (basename $f))
    end

## Zakładki

Każdy panel ma pasek zakładek, który leży między polem ścieżki a nagłówkami kolumn.

- **+** (albo Ctrl+T, albo podwójne kliknięcie w puste miejsce paska) otwiera nową zakładkę.
- **Ctrl+W**, krzyżyk lub środkowy przycisk myszy zamykają zakładkę. Zamknięcie ostatniej zakładki chowa cały pasek, a przycisk Zakładki L/P na górze się odznacza. Tym samym przyciskiem włączysz pasek z powrotem.
- **Ctrl+Tab / Ctrl+Shift+Tab** przełączają zakładki.
- Gdy zakładek jest dużo, pasek przewiniesz **kółkiem myszy** albo **chwytając go** i przesuwając, tak jak pasek dysków. Kolejność zmienisz prawym przyciskiem myszy: „Przesuń w lewo / w prawo”. W tym menu są też „Powiel” i „Zamknij pozostałe”.
- Każda zakładka ma własną historię (Wstecz/Dalej). Zakładki są zapamiętywane po zamknięciu programu.
- Przyciski **Zakładki L** i **Zakładki P** na górnym pasku (oraz Ctrl+Shift+3 i Ctrl+Shift+4) chowają i pokazują pasek zakładek osobno w każdym panelu.
- W Opcjach, w zakładce „Zakładki”, włączasz pasek dla każdego panelu i wybierasz, czy nowa zakładka otwiera się w bieżącym folderze, czy w katalogu domowym.

### Sesje (1.7)

Sesja to zapisany zestaw zakładek obu paneli, np. „Amiga” (dyski .hdf, WHDLoad, folder Amiberry) albo „Projekty”.

- **Przejdź → Sesje → Zapisz bieżący układ jako sesję…** (**Ctrl+Alt+S**): podajesz nazwę. Ta sama nazwa nadpisuje sesję.
- Kliknięcie sesji w menu (albo **Ctrl+Alt+1 … 9** dla pierwszych dziewięciu) przełącza oba panele na jej zakładki
  i widoki. Gdy zakładek jest więcej niż jedna, pasek zakładek sam się pokazuje.
- **Zarządzaj sesjami…**: przełącz, nadpisz bieżącym układem, zmień nazwę, przesuń wyżej/niżej (to zmienia numer
  skrótu), usuń.

## Filtrowanie

Pod każdą listą plików, nad paskiem informacji, jest pasek filtrowania. **Ctrl+I** przenosi do niego kursor.

- **Wzorzec glob**: np. `*.jpg *.png` (kilka wzorców oddzielasz spacją lub średnikiem). Tekst bez `*` szuka fragmentu nazwy.
- **Tekst**: fragment nazwy. **Wyrażenie regularne**: np. `^img_\d+`. Błędne wyrażenie podświetla pole na czerwono.
- **Aa** włącza rozróżnianie wielkości liter.
- **Kłódka** zachowuje filtr po zmianie folderu. Bez niej filtr czyści się przy przejściu do innego folderu.
- **Enter** albo **strzałka w dół** wraca do listy. **Esc** lub **X** czyści filtr.
- Operacje (F5, F6, F8, zaznacz wszystko) dotyczą tylko widocznych plików.

## Opcje (Ustawienia → Opcje…, Ctrl+P)

- **Operacje na plikach**: ostrzeżenie przed nadpisaniem istniejącego pliku oraz potwierdzanie
  kopiowania i przenoszenia. Każdą z tych opcji można osobno włączyć lub wyłączyć. Od 2.0 także
  „Nowy katalog/plik od razu ustawiaj na miejscu wg sortowania” (domyślnie włączone).
- **Menu kontekstowe**: zaznaczasz, które funkcje mają się pokazywać, zmieniasz kolejność
  i dodajesz separatory. Przycisk „Domyślne” przywraca początkowy układ.
- **Wygląd i terminal**: wbudowany ciemny motyw, polecenie terminala oraz pasek „Komunikaty systemowe” pod przyciskami, który można włączyć lub wyłączyć. Komunikaty znikają same po kilku sekundach.
  Tu też włączysz **miniatury w widoku ikon** (domyślnie włączone, z limitem rozmiaru pliku, domyślnie 50 MB)
  i **upuszczanie plików na ulubione programy**.
- **Emulatory i 3D** (1.3): wybór emulatora Amigi (Amiberry albo FS-UAE), polecenia VICE / Amiberry / FS-UAE,
  model Amigi dla dyskietek i dysków (patrz „Uruchom w emulatorze”) oraz polecenie przeglądarki obiektów 3D
  (puste = wykryj sam: F3D, Exhibit, MeshLab, Blender, także flatpaki).
- **Operacje na plikach** ma od 1.3 też „Pytaj przed przeniesieniem do kosza”. Pole „Nie pytaj więcej” w oknach
  pytań wyłącza odpowiednią opcję tutaj.
- **Kolory i czcionki**: sześć kolorów wbudowanego ciemnego motywu (tło listy, tło okna i pasków, tekst,
  zaznaczenie i ramka aktywnego panelu, przyciski, paski zajętości dysków). Kliknij kolor, żeby go zmienić.
  Lista **Gotowy zestaw** ustawia wszystkie kolory naraz: Grafit (domyślny), Klasyczny commander (granat), Nord,
  Dracula, Gruvbox, Solarized ciemny, Garuda (fiolet), Zielony terminal. Wybór zestawu włącza też wbudowany ciemny motyw.
  „Kolory domyślne” przywraca początkowe. Kolory działają przy włączonym wbudowanym ciemnym motywie,
  w wyglądzie systemu kolory ustawia KDE. Poniżej: **czcionka programu** i osobno **czcionka list plików**
  (obie działają w każdym motywie; strzałka obok przywraca systemową).

![Kolory i czcionki](zrzut-kolory.png)

## Menu główne

- **Plik**: Nowy folder (F7), Nowy plik (Ctrl+N), Otwórz, Podgląd, Edytuj, Właściwości (Alt+Enter), Spakuj, Rozpakuj,
  Zmień nazwę, Usuń, Usuń na zawsze, Terminal tutaj, Zakończ.
- **Edycja**: schowek, Zaznacz/Odznacz wszystko, **Odwróć zaznaczenie** (Num *), **Zaznacz grupę** (Num +, np. `*.jpg *.png`),
  **Odznacz grupę** (Num −), **Zaznacz to samo rozszerzenie** (Alt+Num +), **Kopiuj ścieżkę** (Ctrl+Shift+C), Kopiuj nazwy plików, Filtrowanie.
- **Widok**: tryby widoku, **Odśwież** (Ctrl+R), **Wyrównaj panele 50/50** (od 2.0 tutaj), powiększenie, ukryte pliki, motyw, paski.
- **Przejdź**: Wstecz/Dalej/W górę (Alt+strzałki), Katalog domowy (Alt+Home), Katalog główny, Kosz, Sieć,
  **Przejdź do…** (Ctrl+L, kursor w pasku ścieżki), Ten sam folder, Zamień panele, zakładki, **Sesje** (1.7).
- **Narzędzia** (od 2.0 w grupach oddzielonych kreskami: ogólne, muzyka w tle, porównania i hex, C64 i dyskietki):
  - **Szukaj plików** (Alt+F7 albo Ctrl+F): nazwa (kilka wzorców), tekst w środku pliku, podfoldery, ukryte; dwuklik pokazuje plik w panelu;
  - **Porównaj katalogi** (Shift+F2): zaznacza w obu panelach pliki, których brakuje po drugiej stronie, są nowsze albo mają inny rozmiar;
  - **Masowa zmiana nazw** (Ctrl+M): maska nazwy i rozszerzenia z polami `[N]` nazwa, `[N1-3]` znaki 1–3,
    `[C]` licznik (start, krok, liczba cyfr), `[D]` data, `[T]` godzina, `[P]` folder; Szukaj/Zamień (też wyrażenia regularne),
    wielkość liter. Podgląd na żywo, konflikty na czerwono, przycisk **Cofnij**;
  - **Konwertuj grafiki** (Ctrl+Shift+G): JPG, PNG, WEBP, BMP, TIFF, ICO (oraz AVIF/HEIC, jeśli KDE ma wtyczki),
    od 1.7 także z obrazków **IFF/ILBM** (Amiga, też HAM/EHB) i **Koala Painter** (C64, `.koa`/`.kla` albo `?pic …`),
    jakość/kompresja, zmiana rozdzielczości (procent, zmieść w ramce, dokładnie; gotowe rozmiary 4K/Full HD/HD/…),
    obrót wg EXIF, białe tło zamiast przezroczystości, zapis obok, w drugim panelu albo w podfolderze, dopisek do nazwy;
  - **Synchronizuj katalogi** (Ctrl+Shift+Y): lewy i prawy panel, w obie strony (nowsze wygrywają), lewy → prawy,
    prawy → lewy albo lustro (usuwa nadmiarowe do kosza, z pytaniem). Lista różnic z akcjami; dwuklik zmienia akcję wiersza;
  - **Suma kontrolna**: SHA-256 zaznaczonych plików i sprawdzenie wklejonej sumy (np. pobranego ISO);
  - **Edytor hex**, **Porównaj pliki (hex)**, **Porównaj pliki tekstowe** (Ctrl+Shift+K), **Szukacz wartości**
    (Ctrl+Shift+W), **Sektory dyskietki** (Ctrl+Shift+B) – opisane w osobnych rozdziałach;
  - **Zrób spis folderu**, **Porównaj spisy**, **Szukaj w spisach**, **Odtwarzaj w tle** (1.6–1.7);
  - **Pokaz slajdów** (Ctrl+Alt+I), **Pokaz tapet z folderu**, **Zatrzymaj muzykę** (Ctrl+Alt+End), **Edytor znaków C64**
    (Ctrl+Alt+C) – 1.8;
  - **Na taśmę C64** (Ctrl+Alt+W), **Odczytaj taśmę C64**, **Obrazek na C64** (Ctrl+Alt+K) – 1.9;
  - Wtyczki, Dodaj miejsce, Dodaj ulubiony program.
- **Ustawienia**: Opcje (Ctrl+P), Otwórz plik konfiguracji, **Zapamiętaj układ** (Ctrl+Shift+S, od 2.0 tutaj), **Zrób kopię ustawień**, **Przywróć ustawienia z kopii** (1.9).
- **Pomoc**: **Skróty klawiszowe** (F1, z wyszukiwaniem), Dokumentacja (ten PDF), **Sprawdź program** i **Dziennik
  błędów** (1.9), **Sprawdź aktualizacje** (1.8 – porównuje z wersją na GitHubie; można włączyć sprawdzanie raz
  dziennie przy starcie), O programie.

![Masowa zmiana nazw](zrzut-zmiana-nazw.png)

![Konwersja grafik](zrzut-konwersja.png)

Wszystkie nowe polecenia można też przypisać do przycisków na dole i dodać do menu pod PPM (Opcje → Menu kontekstowe).

## Serwery SFTP i FTP (Ctrl+Shift+N, 1.4)

Okno **Serwery SFTP/FTP** (Ctrl+Shift+N, menu Przejdź albo „Zarządzaj serwerami…” w widoku Sieć) trzyma listę
Twoich serwerów: nazwa, rodzaj (SFTP, FTP, FTPS, WebDAV, SMB), adres, port, użytkownik i folder startowy.
**Połącz w lewym / w prawym** (albo Enter, dwuklik) otwiera serwer w panelu jak zwykły folder – działa
kopiowanie F5/F6 w obie strony, podgląd, edycja, usuwanie. Zapisane serwery są też w widoku **Sieć**
w sekcji „Moje serwery”.

- Łączenie robi KDE (kio-fuse) – przy pierwszym razie pyta o hasło i może je zapamiętać w portfelu KWallet.
  Rav Commander haseł nie zapisuje.
- Gdy kio-fuse nie ma, próbuje gio (gvfs), a dla SFTP na końcu **sshfs**: najpierw kluczem SSH, potem pyta
  o hasło. Serwer z sshfs ma w oknie przycisk **Rozłącz sshfs**.
- Instalacja: `sudo pacman -S kio-fuse` (najlepiej), zapasowo `gvfs` i `sshfs`.

![Serwery SFTP/FTP](zrzut-serwery.png)

## Instalacja jako program w systemie (pakiet pacmana)

W katalogu `packaging/arch` jest gotowy **PKGBUILD**. Po instalacji Rav Commander jest zwykłym programem:
ma wpis w menu KDE z ikoną i uruchamia się poleceniem `ravcommander`. Korzysta z systemowego PySide6,
więc wygląd zostaje taki jak w KDE.

    cd ~/Projekty/ravcommander/packaging/arch
    makepkg -si                  # zbuduj i zainstaluj (zapyta o hasło)
    sudo pacman -R ravcommander  # odinstaluj

- **Aktualizacja po zmianach w kodzie**: w `PKGBUILD` zwiększ `pkgrel=1` na `pkgrel=2` (albo `pkgver`), potem znowu `makepkg -si`.
- Pakiet instaluje program w `/usr/share/ravcommander`, polecenie w `/usr/bin/ravcommander`,
  a dokumentację w `/usr/share/doc/ravcommander`. Ustawienia zostają w `~/.config/rav-commander`.
- Programy dodatkowe (7zip, kio-fuse, gparted…) są w `optdepends`, więc pacman pokaże, co jeszcze warto doinstalować.
- Po instalacji z pakietu stary skrót z katalogu projektu nie jest potrzebny.

### AUR (1.4)

W `packaging/aur` jest PKGBUILD dla AUR, `.SRCINFO`, skrypt `zrob-wydanie.sh` (paczka źródeł i próbne
budowanie: `bash zrob-wydanie.sh --test`) i instrukcja `CZYTAJ-MNIE.md`. AUR przyjmuje tylko programy, których
kod jest publicznie w internecie, więc do wysłania potrzebne są: licencja, publiczne repozytorium
(np. GitHub) z tagiem `v1.4` i konto w AUR. Potem każdy zainstaluje program przez `yay -S ravcommander`.

## Wersja jednoplikowa (na inny komputer)

`packaging/onefile/build-onefile.sh` buduje przez **Nuitkę** jeden plik `dist/RavCommander`, który działa
bez instalowania Pythona. Wady: plik ma 150–250 MB, zawiera własne Qt (wygląd może odbiegać od KDE),
a pierwsza kompilacja trwa kilka–kilkanaście minut. Przygotowanie (raz):

    sudo pacman -S gcc patchelf ccache
    python3 -m venv ~/.venv-nuitka && ~/.venv-nuitka/bin/pip install nuitka pyside6 zstandard
    ~/Projekty/ravcommander/packaging/onefile/build-onefile.sh

## Edytor hex (1.4)

![Edytor hex](zrzut-hex.png)

Otwierasz go skrótem **Ctrl+Shift+F4** (zaznaczone pliki, do 8 naraz), z menu Narzędzia albo przyciskiem
**Edytuj hex** w podglądzie (edytor otworzy się w miejscu, gdzie stał kursor w podglądzie).

- Trzy kolumny: **adres** (szesnastkowo), **16 bajtów** w hex i te same bajty jako **tekst**. Bajty zerowe są przygaszone,
  zmienione – czerwone.
- **Edycja** (pole w lewym górnym rogu) włącza nadpisywanie: w kolumnie hex piszesz cyfry 0–9 A–F, w kolumnie tekstu –
  znaki. **Tab** przełącza kolumnę. Rozmiar pliku się nie zmienia (nie ma wstawiania ani usuwania bajtów – to bezpieczne
  dla obrazów dysków, ROM-ów i zapisanych gier).
- **Ctrl+Z** cofa, **Odrzuć zmiany** wraca do pliku z dysku, **Ctrl+S** zapisuje. Przy zapisie powstaje kopia
  `nazwa.bak` obok (pole **Kopia .bak**). Przy zamykaniu z niezapisanymi zmianami program pyta.
- **Ctrl+F** – szukanie: **Tekst** (bez rozróżniania wielkości liter, chyba że zaznaczysz **Aa**) albo **Hex**
  (np. `4F 4B 00`). **F3** / **Shift+F3** – następny / poprzedni. **Ctrl+G** – idź do adresu: `1024`, `0x400`, `$400`,
  albo względnie `+16`, `-0x10`.
- Shift+strzałki albo przeciąganie myszą zaznacza bajty, **Ctrl+C** kopiuje je (z kolumny hex jako `4F 4B`, z kolumny
  tekstu jako tekst), **Ctrl+V** wkleja (nadpisuje) od kursora. **Ctrl+kółko** zmienia wielkość czcionki.
- Na dole: adres, wartość bajtu (dziesiętnie, hex, binarnie, ze znakiem) i liczby 16/32-bitowe LE/BE spod kursora.
- Plików z archiwów i bez prawa zapisu nie można zmieniać (tylko podgląd).

### Porównanie dwóch plików w hex (Ctrl+Shift+F3)

![Porównanie plików hex](zrzut-hex-porownanie.png)

Zaznacz **dwa pliki** i naciśnij **Ctrl+Shift+F3** (albo Ctrl+Shift+F4 – przy dwóch plikach też otwiera porównanie).
Działa też jeden plik zaznaczony w aktywnym panelu i kursor na pliku w drugim panelu. Lewy plik jest po lewej, prawy po prawej,
przewijanie i kursor chodzą razem, a **różne bajty są na czerwono**.

- **F7 / Shift+F7** (albo przyciski) – następna / poprzednia różnica. **Ctrl+G** – idź do adresu.
- Lista po prawej: każde miejsce różnicy z adresem, liczbą bajtów i wartościami po obu stronach (jeden bajt także
  dziesiętnie, np. `03 (3)` → `02 (2)`). Kliknięcie przenosi do tego miejsca. Pod spodem pasek pokazuje wartość pod kursorem
  w obu plikach (bajt i liczba 16-bitowa).
- **Edycja** pozwala zmieniać bajty w obu plikach, **Kopiuj bajty →** przepisuje zaznaczenie (albo ciąg różnic pod kursorem)
  z pliku, w którym stoi kursor, do drugiego. **Zapisz** (Ctrl+S) zapisuje oba, z kopią `.bak`.

Gdy pliki różnią się rozmiarem o więcej niż 1 MB, program najpierw pyta, czy porównywać (to zwykle zupełnie inne pliki).
Próg zmienisz w **Opcje → Operacje na plikach**; 0 = porównuj wszystko bez pytania.

Przykład – życia w grze: zapisz stan gry, strać jedno życie, zapisz drugi raz i porównaj oba pliki. Na liście szukaj miejsca,
gdzie wartość zmalała o 1 (np. `03 (3)` → `02 (2)`), wpisz tam więcej (np. `09`), zapisz i wczytaj stan w grze.
Pewniej jest zrobić trzeci zapis po stracie kolejnego życia – właściwy bajt zmniejszy się znowu.

### Porównanie zrzutów emulatora (1.7)

Gdy oba porównywane pliki to **zrzuty stanu emulatora** – VICE (`.vsf`) albo WinUAE/FS-UAE/Amiberry (`.uss`) – okno
porównuje **samą pamięć komputera** (64 KB C64 albo Chip RAM Amigi) zamiast całych plików. Adresy są wtedy takie jak
w monitorze emulatora (`$0810`, `$01A2C4`), a lista różnic i pasek na dole mówią, co to za miejsce
(strona zerowa, ekran, wskaźniki sprite'ów, SID, program BASIC…). **Ctrl+G** z `$adres` skacze do adresu w pamięci.
Zrzuty są tylko do odczytu (wartość zmienisz w monitorze emulatora). Przycisk **Szukacz wartości** dostaje oryginalne zrzuty.

### Zakładki w edytorze hex (1.5)

![Zakładki w edytorze hex](zrzut-hex-zakladki.png)

Po prawej stronie edytora są dwie karty: **Zakładki** i **Disassembler**.

- **Ctrl+D** (albo **Dodaj**) – zakładka na kursorze albo na zaznaczonych bajtach: nazwa (np. „życia”), adres i typ
  liczby (8 bit, 16/32 bit LE – PC i C64, 16/32 bit BE – Amiga, BCD).
- Lista pokazuje **bieżącą wartość** każdej zakładki, a zakładki są podkreślone na niebiesko w bajtach.
  Kliknięcie przenosi do adresu, **dwuklik na wartości** wpisuje nową liczbę (przy włączonej Edycji; zapis Ctrl+S).
  Prawy przycisk: zmień, usuń.
- Zakładki są zapamiętane dla każdego pliku (`~/.config/rav-commander/hex-zakladki.json`). **Z innego pliku…** kopiuje
  zakładki z innego pliku – np. z innego zapisu tej samej gry.

### Disassembler 6502 i 68000 (1.5)

![Disassembler](zrzut-disasm.png)

Karta **Disassembler** w edytorze hex, a w podglądzie F3 przycisk **Disasm** obok szukania.

- Procesor: **6502 (C64)** albo **68000 (Amiga)**. Program sam rozpoznaje pliki **PRG** z C64 (adres ładowania z pierwszych
  dwóch bajtów, start z `SYS 2061` w BASIC-u) i **pliki wykonywalne Amigi** (pierwszy hunk kodu = adres 0).
- **Baza** – adres w pamięci bajtu 0 pliku (`$C000`, `0x1000`). Dla innych plików ustaw ręcznie.
- Lista zaczyna się od kursora w hex (**Za kursorem**). Kliknięcie w rozkaz zaznacza jego bajty, **dwuklik na skoku**
  (JSR, JMP, BNE…, `bsr`, `jsr`, `bra`…) przechodzi pod adres docelowy, **◀** wraca. **Start kodu** – początek programu.
- 6502: rozkazy nieoficjalne (często w grach i demach) są małymi literami, np. `lax`, `sax`. Nieznane bajty to `.byte`,
  w 68000 – `dc.w`.
- **Zapisz .asm…** (1.6) zapisuje cały program jako plik źródłowy z etykietami (`L_080f:`), a wywołania KERNAL-a
  dostają nazwy (`jsr CHROUT`). Dla 6502 plik jest dla **64tass** i kompiluje się z powrotem do identycznego pliku
  (polecenie jest w nagłówku: `64tass --cbm-prg -o gra.prg gra.asm`). Program dekoduje wszystko od startu kodu po kolei,
  więc dane za kodem też wyglądają jak rozkazy. Przy przeróbkach zamień je na `.byte`. Dla 68000 powstaje plik `.s`
  dla **vasm** (`vasmm68k_mot`), z hunkami kodu i etykietami skoków. Służy do czytania, bo relokacje i dane nie są
  odtworzone.

### Grafika C64 w edytorze hex (1.6)

![Grafika C64](zrzut-grafika-c64.png)

Karta **Grafika C64** obok Zakładek i Disassemblera pokazuje bajty od kursora jako obrazki:
**sprite'y hires / multicolor** (24×21, co 64 bajty) albo **znaki hires / multicolor** (8×8, co 8 bajtów).
**ile** to liczba obrazków, **×** to powiększenie, a **Wyrównaj** zaczyna od pełnego bloku. Dla `.prg` wyrównanie liczy
się według adresu w pamięci C64, a pod sprite'ami jest adres i numer bloku (wartość, którą gra wpisuje do `$07F8–$07FF`).
Kliknięcie obrazka przenosi kursor hex na jego pierwszy bajt. Przewijaj hex i patrz, kiedy pojawi się statek albo
ludzik z gry.

### Edytor sprite'ów i znaków (1.7)

![Edytor sprite'ów](zrzut-edytor-sprite.png)

Pod siatką obrazków jest powiększony **wybrany sprite albo znak** (kliknij go w siatce). Żeby rysować, włącz
**Edycja** u góry okna edytora hex.

- **Lewy przycisk** maluje wybranym kolorem, **prawy** tłem. Kolory wybierasz przyciskami nad obrazkiem
  (hires: tło i piksel, multicolor: tło i trzy kolory). **PPM na kolorze** zmienia kolor z palety C64,
  tylko do oglądania, bo kolory sprite'a ustawia gra w rejestrach VIC.
- Narzędzia: wyczyść, odbij w poziomie / w pionie, negatyw, przesuń o piksel w cztery strony (w kółko).
- Zmiany trafiają do edytora hex: bajty robią się czerwone, **Ctrl+Z** cofa, **Zapisz** zapisuje plik
  (z kopią `.bak`, jeśli zaznaczona).
- **Zapisz do pliku…**: sprite albo znak jako **.png** (powiększony ×4) albo surowe bajty **.bin**
  (64 bajty sprite'a, 8 bajtów znaku). **Wczytaj .bin…** wstawia bajty z pliku w miejsce wybranego obrazka.

## Szukacz wartości w zapisach gier (Ctrl+Shift+W, 1.5)

![Szukacz wartości](zrzut-szukacz.png)

Do szukania, gdzie gra trzyma np. liczbę żyć, pieniądze albo poziom.

1. W grze zrób zapis i zapamiętaj wartość (np. 3 życia). Strać życie, zrób drugi zapis (2 życia), potem trzeci.
2. Zaznacz pliki zapisów w panelu i naciśnij **Ctrl+Shift+W** (albo Narzędzia → Szukacz wartości, albo przycisk w edytorze hex).
   Pliki są ułożone od najstarszego – kolejność zmienisz strzałkami.
3. Przy każdym pliku wybierz warunek: **= wartość** (wpisz liczbę), **mniejsza / większa niż poprzednio**, **bez zmian**,
   **zmieniona**, **mniejsza / większa o 1** albo **dowolna**. Gdy nie znasz liczby (np. pasek energii), użyj samych
   „mniejsza” / „większa”.
4. **Szukaj**. Zostają adresy, które pasują we wszystkich plikach. Przy wielu wynikach dołóż kolejny zapis i szukaj znowu –
   pole **Szukaj tylko wśród obecnych wyników** zawęża listę.

- Sprawdzane zapisy liczby: **8 bit**, **16 bit LE** i **BE**, opcjonalnie 32 bit; **BCD** (liczba `25` zapisana jako bajt
  `0x25`, częste w punktacji na C64 i Amidze) i **o 1 mniej** (gra pokazuje 3 życia, a w pliku jest 2).
- Wynik: **Pokaż w edytorze hex**, **Dodaj zakładkę…** (we wszystkich plikach z listy) albo **Zmień wartość w pliku…**
  – wpisuje nową liczbę od razu do wybranego zapisu (z kopią `.bak`).

**Zrzuty pamięci emulatora (1.6).** Gdy gra nie ma zapisów, zrób w emulatorze kilka **snapshotów** (VICE: Plik →
Zapisz zrzut stanu, `.vsf`; WinUAE / FS-UAE / Amiberry: zapis stanu `.uss`), za każdym razem przy innej liczbie żyć,
i dodaj je do szukacza jak zapisy. Program wyciąga z nich pamięć komputera (C64: 64 KB, Amiga: Chip RAM), a wyniki
są **adresami w pamięci**, np. `$0810` albo `$01C1A2`. Wpiszesz je w monitorze emulatora (VICE: Alt+H, `> 0810 09`)
albo w Action Replay. W VICE działa też **Zmień wartość w pliku…**. Stany UAE są zwykle skompresowane, więc tam
wartość zmienisz w monitorze emulatora. Obsługa zrzutów była sprawdzona na plikach testowych, a nie na prawdziwych
zrzutach z VICE i Amiberry.

## Wtyczki (1.4)

Wtyczka to plik `.py` w folderze **`~/.config/rav-commander/wtyczki/`** (Narzędzia → Wtyczki → Otwórz folder wtyczek).
Przy pierwszym uruchomieniu program kładzie tam pięć przykładów z komentarzami (`przyklad_1_witaj.py` …) i ściągę
`CZYTAJ-MNIE.txt`. Najprostsza wtyczka:

    @polecenie("Witaj", skrot="Ctrl+Alt+W", ikona="face-smile")
    def witaj(rc):
        rc.komunikat(f"Zaznaczonych plików: {len(rc.zaznaczone)}")

- Każda funkcja z `@polecenie` jest w menu **Narzędzia → Wtyczki**, można ją przypiąć do przycisku na dole
  (PPM na przycisku → funkcja z listy) i dodać do menu pod prawym przyciskiem (Opcje → Menu kontekstowe).
- `rc` daje: `rc.zaznaczone`, `rc.plik`, `rc.folder`, `rc.drugi_folder`, `rc.pliki`; okienka `rc.komunikat`,
  `rc.pytanie`, `rc.zapytaj`, `rc.wybierz`, `rc.pokaz_tekst`, `rc.pasek`; działania `rc.odswiez`, `rc.przejdz`,
  `rc.zaznacz`, `rc.otworz`, `rc.kopiuj`, `rc.przenies`, `rc.uruchom` (fish, też w terminalu albo z wynikiem), `rc.schowek`.
  Od 1.6 także `rc.rozpakuj(pliki)` (pliki z archiwum albo obrazu dysku jako prawdziwe pliki do czytania)
  i `rc.jest_program("lame")`. Pełny opis z przykładami jest w `CZYTAJ-MNIE.txt`.
- **Przykład 8 (1.6): muzyka MOD/SID do MP3.** Zaznacz moduły (`.mod .xm .s3m .it`, amigowe `mod.*`) i pliki `.sid`
  i uruchom **Narzędzia → Wtyczki → Przykład: muzyka MOD/SID do MP3**. Wybierasz jakość (192, 320 kbit/s albo VBR),
  a dla SID-ów długość nagrania, bo SID-y często grają w kółko. W Konsole widać postęp, a MP3 z tytułem i autorem
  z nagłówka trafiają do folderu w drugim panelu. Potrzebne programy: `sudo pacman -S libopenmpt sidplayfp lame`.
- Po zmianie pliku: **Ctrl+Alt+R** (Przeładuj wtyczki) – bez restartu programu.
- **Nowa wtyczka…** tworzy plik z gotowym szkieletem i otwiera go w Kate.
- Błąd we wtyczce nie wyłącza programu: pojawia się okno z opisem, numerem linii i przyciskiem „Otwórz plik wtyczki”.
- Pliki zaczynające się od `_` są pomijane (tak wyłączysz wtyczkę bez kasowania).

### Własny podgląd F3 z wtyczki (1.5)

Wtyczka może pokazywać swoje formaty plików w podglądzie (F3 i widok „Podgląd” w panelu):

    @podglad("*.lev", "*.map", nazwa="Poziomy mojej gry")
    def poziom(plik, p):
        dane = plik.read_bytes()
        p.tekst(f"Rozmiar poziomu: {dane[0]} × {dane[1]}")
        p.tabela(["Nazwa", "Wartość"], [["życia", dane[2]], ["czas", dane[3]]])

- `plik` to plik pod kursorem (Path), `p` buduje podgląd: `p.tekst`, `p.html`, `p.tabela`, `p.obraz` (plik albo QImage),
  `p.piksele(szerokość, wysokość, kolory, paleta)` – obrazek z pikseli (grafika z gier) i `p.pasek` – opis pod podglądem.
- `return False` oznacza „to jednak nie mój plik” – wtedy jest zwykły podgląd. Podgląd z wtyczki ma pierwszeństwo
  przed wbudowanym (oprócz przycisku Hex).
- Błąd w funkcji podglądu nie otwiera okienka – opis błędu pojawia się w podglądzie. Po poprawce **Ctrl+Alt+R**.
- Nowe przykłady (dochodzą same, także gdy folder wtyczek już był): `przyklad_6_podglad_csv.py` (pliki CSV jako tabela)
  i `przyklad_7_podglad_koala.py` (obrazki Koala Paintera z C64 rysowane piksel po pikselu).

## Porównanie plików tekstowych (Ctrl+Shift+K, 1.5)

![Porównanie plików tekstowych](zrzut-tekst-porownanie.png)

Zaznacz dwa pliki (albo jeden tutaj i kursor na pliku w drugim panelu) i naciśnij **Ctrl+Shift+K** (Narzędzia →
Porównaj pliki tekstowe).

- Wiersze są wyrównane obok siebie: **zielony** – dodane, **czerwony** – usunięte, **niebieski** – zmienione (różne
  znaki w wierszu mocniejszym kolorem). Puste szare paski stoją tam, gdzie po drugiej stronie są dodatkowe wiersze.
- **F7 / Shift+F7** – następna / poprzednia zmiana; kliknięcie w zmianę też ją wybiera.
- **Lewy → prawy** (Alt+→) i **Lewy ← prawy** (Alt+←) przenoszą bieżącą zmianę na drugą stronę. **Zapisz** (Ctrl+S)
  zapisuje zmienione pliki, z kopią `.bak` (kodowanie pliku zostaje: UTF-8, CP1250 albo Latin-1).
- **Ignoruj odstępy** i **Ignoruj wielkość liter** pomijają takie różnice.
- Pliki binarne: program proponuje porównanie hex.

## Porównywanie katalogów (Shift+F2, 1.4)

![Porównanie katalogów](zrzut-porownanie.png)

Porównuje foldery z lewego i prawego panelu i koloruje różnice w obu panelach:
**niebieski** – nie ma tego po drugiej stronie, **zielony** – nowszy, **szary tekst** – starszy,
**pomarańczowy** – inny, ale nie wiadomo który lepszy (ta sama data, inny rozmiar albo folder z różnicami w obie strony).

Pod panelami pojawia się pasek z podsumowaniem i przyciskami:
- **Kopiuj → (n)** / **← Kopiuj (n)** – brakujące i nowsze w jedną stronę,
- **⇄ Synchronizuj** – w obie strony naraz,
- **Zaznacz różnice** – zaznacza je w panelach (np. żeby skopiować tylko część),
- **↻** porównuje jeszcze raz, **✕** (albo Shift+F2 drugi raz, albo wejście do innego folderu) kończy.

Kopiowanie idzie zwykłym oknem kopiowania z zasadą **„zastąp tylko starsze”**, więc nowszy plik nigdy nie zostanie nadpisany
starszym; pomarańczowe pliki trzeba rozstrzygnąć samemu. Opcje na pasku: **Podfoldery** (zagląda do folderów o tej samej
nazwie: folder jest zielony, gdy w środku są tylko nowsze pliki) i **Zawartość** (pliki tego samego rozmiaru porównuje
bajt po bajcie). Pełne okno synchronizacji z listą plików nadal jest pod **Ctrl+Shift+Y**.

**Dwuklik na różniącym się pliku** (1.6) otwiera porównanie z plikiem o tej samej nazwie po drugiej stronie: tekstowe
(jak Ctrl+Shift+K) albo w hex dla plików binarnych. Lewy panel jest zawsze po lewej.

## Spis folderu albo serwera (Ctrl+Shift+L, 1.6)

Do sprawdzania, co leży na innym komputerze, bez włączania go za każdym razem.

1. Wejdź w panelu do folderu, który chcesz spisać, np. udziału drugiego komputera przez **Sieć** albo
   **Serwery SFTP** (Ctrl+Shift+N), albo zaznacz ten folder.
2. **Narzędzia → Zrób spis folderu…** (Ctrl+Shift+L). Nazwa podpowiada się sama (komputer, udział i data),
   domyślnie spis trafia do `~/Dokumenty/Spisy`. Możesz pominąć ukryte pliki.
3. Po skanowaniu powstają dwa pliki:
   - **`nazwa.rcspis`**: otwierasz go w Rav Commanderze jak folder (dwuklik). Widzisz wszystkie foldery i pliki
     z rozmiarami i datami, możesz sortować, filtrować, liczyć rozmiar folderów spacją i szukać. Samych plików
     w spisie nie ma, więc kopiowanie z niego pokaże komunikat.
   - **`nazwa.txt`**: drzewko jak z polecenia `tree`, z liczbą plików i rozmiarem każdego folderu.
     Otworzysz je w każdym edytorze albo wydrukujesz.

Spis to zdjęcie stanu z jednego dnia. Po zmianach na serwerze zrób nowy, bo data w nazwie je rozróżnia.

### Porównanie spisów i szukanie w spisach (1.7)

- **Narzędzia → Porównaj spisy…** (**Ctrl+Alt+L**): wybierz starszy i nowszy spis (jeśli dwa pliki .rcspis są
  zaznaczone albo stoją pod kursorem w obu panelach, okno porówna je od razu). Karty **Przybyło**, **Zniknęło**
  i **Zmienione** (inny rozmiar albo data). Folder, który przybył lub zniknął w całości, jest na liście raz,
  z rozmiarem całej zawartości.
- **Narzędzia → Szukaj w spisach…** (**Ctrl+Alt+F**): wpisz nazwę albo jej fragment (`turrican`) lub wzorzec
  (`*.adf`, `gra*.lha`). Program przeszukuje wszystkie spisy z folderu spisów (domyślnie `~/Dokumenty/Spisy`,
  razem z podfolderami). Przyciskiem **Folder spisów…** dodasz inny folder.
- W obu oknach **dwuklik** otwiera spis w aktywnym panelu i ustawia kursor na tym pliku.

## Tapety i pokaz slajdów (1.8)

**Ustaw jako tapetę na** – PPM na pliku graficznym (też w podglądzie F3 i w pokazie slajdów). Najpierw wybierasz ekran
(Ekran 1, Ekran 2, … z nazwą wyjścia i rozdzielczością, na końcu **Wszystkie ekrany**), potem tryb:
przycięta (wypełnia ekran), dopasowana (cała, z marginesem), rozciągnięta, wyśrodkowana, kafelki (też tylko
w pionie / w poziomie). Bez dodatkowych okien.

- Plik jest **kopiowany** do `~/.local/share/wallpapers` (od 1.9; oryginał zostaje) – tapety z dysków montowanych
  po starcie systemu się nie wczytywały. Ten sam plik nie jest kopiowany drugi raz.
- Obrazki, których KDE nie zna (IFF z Amigi, Koala z C64), są od razu zamieniane na PNG w katalogu tapet
  (oryginał zostaje na miejscu).
- **Retro: ostre piksele** – mała grafika (Amiga, C64) powiększona całkowitą krotnością (×3, ×4…) bez wygładzania
  do rozdzielczości ekranu, na środku, a dookoła ramka w kolorze tła obrazka. Obrazy Amigi hires (np. 640×256)
  dostają podwójne linie, żeby nie były spłaszczone. Wynik: `nazwa-retro-1920x1080.png` w katalogu tapet.

**Pokaz tapet z folderu** (PPM na folderze albo Narzędzia): tapeta KDE zmienia się co wybraną liczbę minut, losowo,
alfabetycznie albo od najnowszych, na wybranym ekranie albo na wszystkich. To zwykły pokaz slajdów KDE – zostaje
także po zamknięciu Rav Commandera. Folder poza katalogiem domowym (dysk montowany później) dostaje ostrzeżenie.

**Pokaz slajdów** (Ctrl+Alt+I, przycisk w podglądzie obrazka, PPM na obrazku albo folderze) – obrazki z folderu
na pełnym ekranie, od tego pod kursorem. Małe obrazki retro są powiększane ostrymi pikselami.

| Klawisz | Działanie |
|---|---|
| Spacja | pauza / graj |
| → ← (PgDn PgUp, kółko, klik po prawej/lewej) | następny / poprzedni |
| Home / End | pierwszy / ostatni |
| R | losowa kolejność |
| + / − | dłużej / krócej (2–60 s) |
| F, F11, dwuklik | pełny ekran / okno |
| Esc | koniec |

PPM w pokazie: to samo z menu, czas „Zmieniaj co” i **Ustaw jako tapetę na**. Program pamięta czas i losowanie.

## Edytor znaków C64 (Ctrl+Alt+C, 1.8)

Cały zestaw znaków naraz: 256 znaków 8×8 (2 KB). Po lewej siatka 16×16 (klik wybiera znak, strzałki też),
po prawej duży znak do rysowania: **lewy przycisk** = wybrany kolor, **prawy** = tło. Przyciski: wyczyść, negatyw,
odbicia, obrót o 90°, przesuwanie; Ctrl+Z cofa, Ctrl+C / Ctrl+V kopiuje znak między miejscami.
**Multicolor** pokazuje i rysuje piksele podwójnej szerokości w 4 kolorach; PPM na kolorze zmienia go na inny z palety C64.
Pole **Test** pisze wpisany tekst tym fontem (kody ekranowe: @ A–Z [ ] spacja cyfry).

- Otwiera: `.bin`/`.raw`/`.chr` (2 KB; 4 KB = dwa zestawy, przełącznik u góry), `.prg`/`.64c` (adres ładowania
  zostaje), `.png` (siatka 16×16 znaków – piksel inny niż tło to zapalony bit).
- **Zapisz jako**: `.bin`, `.prg` (pyta o adres, np. 3000) albo `.png` do obejrzenia czy poprawki w programie graficznym.
- Narzędzia → Edytor znaków C64 otwiera plik pod kursorem, jeśli ma rozmiar fontu.
- W edytorze hex na karcie **Grafika C64** przycisk **Cały font…** otwiera 2 KB od zaznaczonego znaku – np. font
  w środku gry. **Zapisz** wpisuje je z powrotem w to samo miejsce pliku (po pytaniu, z kopią w
  `~/.cache/rav-commander/kopie-obrazow`).

## Odtwarzacz muzyki w tle (Ctrl+Alt+P, 1.7)

Zaznacz moduły (MOD, XM, S3M, IT, MED, OKT… oraz amigowe `mod.nazwa`), pliki SID albo zwykłą muzykę (MP3, OGG, FLAC, WAV)
– albo cały folder – i wybierz **PPM → Odtwarzaj w tle** (Ctrl+Alt+P). Nad przyciskami funkcji pojawi się pasek:

- ⏮ ⏯ ⏹ ⏭ – poprzedni (w trakcie utworu: od początku), pauza/graj (**Ctrl+Alt+Spacja**), stop, następny;
- tytuł z nagłówka pliku (MOD, XM, SID: nazwa i autor) i czas;
- **Playlista**: lista utworów, kliknięcie przeskakuje, „Wyczyść playlistę”; **PPM → Dodaj do playlisty** (Ctrl+Alt+A)
  dopisuje kolejne pliki;
- losowa kolejność i powtarzanie (program je pamięta), ✕ zatrzymuje i chowa pasek.

Pliki z archiwów i obrazów dysków (.adf, .lha, .zip…) są najpierw wypakowywane. Grają programy systemowe:
moduły – `openmpt123` (pakiet libopenmpt) albo `xmp`, SID-y – `sidplayfp`, reszta – `mpv` albo `ffplay`
(`sudo pacman -S libopenmpt sidplayfp mpv`). SID-y nie mają końca, więc każdy gra 3 minuty
(klucz `player_sid_seconds` w pliku konfiguracji).

Od 1.8 muzykę zawsze da się wyłączyć: ⏹ na pasku, **Ctrl+Alt+End** („Zatrzymaj muzykę” – także w menu Narzędzia
i na górze menu pod PPM, gdy coś gra). Zatrzymuje też odtwarzanie z podglądu F3.

## Szukanie duplikatów (Ctrl+Shift+D, 1.4)

Narzędzia → Szukaj duplikatów… Szuka jednakowych plików w folderze aktywnego panelu (z podfolderami) i – jeśli zaznaczysz –
także w folderze drugiego panelu. Można ograniczyć nazwy (`*.jpg *.png`, `*.adf *.d64`) i pominąć małe pliki.
Pliki są porównywane po rozmiarze, potem po początku, a na końcu po całej zawartości (skrót BLAKE2), więc wynik jest pewny.

Wynik to grupy jednakowych plików. **Zaznacz…** → „wszystkie oprócz najstarszego / najnowszego / pierwszego” albo
„wszystkie w drugim panelu”, potem **Do kosza**. Z każdej grupy zawsze zostaje co najmniej jeden plik.
Dwuklik na pliku pokazuje go w panelu.

## Kolejka kopiowania (1.4)

Gdy jedno kopiowanie (albo przenoszenie) trwa, następne czeka w kolejce – jego okienko pokazuje „Czeka w kolejce”
i miejsce w kolejności. **Start od razu** uruchamia je równolegle, **Anuluj** usuwa z kolejki. Dzięki temu dwa duże
kopiowania na ten sam dysk nie przeszkadzają sobie. Opcje → Operacje na plikach → „Kolejka kopiowania” wyłącza kolejkę.

## Dodawanie nowych funkcji (przyciski na dole)

Otwórz `ravcommander/actions.py` i dopisz funkcję z dekoratorem `@action`:

    @action("Moja funkcja", key="Ctrl+M", row=1, icon="system-run")
    def moja_funkcja(win):
        for p in win.active.selected_paths():
            ...
        win.refresh_panels()

Przycisk pojawi się sam w rzędzie 0 (górny) lub 1 (dolny), a funkcję będzie można też dodać do menu kontekstowego w Opcjach.
Bez zmieniania kodu programu to samo dają **wtyczki** (rozdział „Wtyczki”).

## Ustawienia i zapamiętywanie układu

Program zapisuje swoje ustawienia sam: większość zmian od razu, a resztę przy zamknięciu. Opcja **Ustawienia → Zapamiętaj układ** (Ctrl+Shift+S) zapisuje wszystko natychmiast, czyli rozmiar okna, szerokości paneli, foldery, zakładki, widoki, układ pasków i przycisków.


`~/.config/rav-commander/config.json`: motyw (`theme`), polecenie terminala (`terminal`, %P = folder), ulubione programy (pasek u góry; prawy klik usuwa,
„Dodaj” dodaje), ulubione foldery, ostatnie ścieżki i widoki paneli.

## Taśmy C64 (1.9)

### Na taśmę C64 (PRG → WAV), Ctrl+Alt+W

Zaznacz jeden albo kilka plików **.prg** (albo jeden gotowy **.tap**) i wybierz **Na taśmę C64** (PPM, menu
Narzędzia albo Ctrl+Alt+W). Program zapisuje je tak, jak robi to `SAVE` w C64 (standardowy zapis z ROM-u, bez turbo):
nagłówek z nazwą, dane, każdy blok dwa razy. Kilka plików trafia po kolei na jedną taśmę – kolejność zmieniasz
myszą na liście.

- **Nazwa na taśmie** – to, co C64 pokaże po `FOUND` (do 16 znaków, polskie litery zamieniane na zwykłe).
- **Zapisz jako**: WAV (do nagrania), TAP (dla emulatora VICE) albo oba.
- **Fala**: prostokątna (domyślnie, najgłośniejsza) albo sinusoidalna (czasem lepsza przy zwykłym magnetofonie).
- **Odwróć fazę** – gdy C64 nic nie znajduje, spróbuj z odwróconą fazą (niektóre kable ją odwracają).
- Wynik trafia do folderu drugiego panelu.

Jak nagrać: wyjście słuchawkowe/liniowe komputera → magnetofon (wejście mikrofonowe/liniowe) albo kabel
audio → C2N. Głośność ok. 70–90%. Na C64: `LOAD` (Enter), PLAY, po `READY.` wpisz `RUN`.
Zwykły zapis z ROM-u jest wolny: ok. 1 KB na 20 sekund (stąd kiedyś turbo).
Gotowy **.tap** (np. gra z turbo) zamieniany jest na WAV wiernie, impuls po impulsie – turbo też zadziała.

### Odczytaj taśmę C64 (WAV → TAP/PRG)

Nagraj kasetę do pliku WAV (np. Audacity, 44 100 Hz), zaznacz go i wybierz **Odczytaj taśmę C64** (PPM na .wav).
Okno od razu pokazuje znalezione pliki (✓ poprawne, ⚠ z błędem sumy kontrolnej – wtedy brana jest druga kopia
bloku). **Zapisz** tworzy .tap (działa w emulatorze także z turbo) i pliki .prg/.seq. Faza: automatycznie
(program próbuje obu), normalna albo odwrócona. Odczytujemy tylko zwykły zapis z ROM-u – programy z turbo
zostają w .tap.

![Odczyt taśmy C64](zrzut-odczyt-tasmy.png)

### Taśmy .tap i .t64 jak foldery

Pliki **.tap** z C64 (z podpisem `C64-TAPE-RAW`) i archiwa **.t64** otwierasz jak folder: widać programy (.prg) i pliki
danych (.seq), można je kopiować F5 i oglądać F3. Bloki z turbo pokazują się jako `blok_01.bin`.
Pliki .tap ze ZX Spectrum działają jak dawniej.

## Obrazek na C64 (Ctrl+Alt+K, 1.9)

PPM na obrazku → **Obrazek na C64** (albo Narzędzia, Ctrl+Alt+K). Po lewej oryginał, po prawej dokładnie to,
co pokaże C64 (z ramką).

![Obrazek na C64](zrzut-obrazek-c64.png)

- **Format**:
  - **Program .prg – multicolor / hires**: samouruchamiający się program – `LOAD`, `RUN` i obrazek jest na ekranie,
    dowolny klawisz wraca do BASIC-a. Opcja **Od razu WAV** robi też dźwięk do nagrania na kasetę (ok. 5 minut).
  - **Koala Painter (.koa)** – multicolor 160×200, do Koali i przeglądarek (Rav Commander pokazuje go pod F3).
  - **Art Studio (.art)** – hires 320×200.
- **Kadrowanie**: dopasuj (z ramką), wypełnij (przytnij), rozciągnij.
- **Dithering**: 0 = płaskie plamy koloru, więcej = wzór kropek i łagodniejsze przejścia.
- **Tło** (multicolor): wspólne dla całego obrazka, automatycznie najczęstszy kolor. **Ramka**: kolor brzegu ekranu.

Ograniczenia C64: w hires w każdym polu 8×8 pikseli mogą być tylko 2 kolory, w multicolor w polu 4×8 (podwójnie
szerokie piksele) 3 kolory plus wspólne tło – program sam dobiera najlepsze kolory dla każdego pola.

## Bezpieczeństwo pracy (1.9)

### Pomoc → Sprawdź program

Lista programów systemowych, z których korzysta Rav Commander (7z, ddjvu, pdftoppm, openmpt123, sidplayfp, vice,
qdbus6, undms…), pogrupowana: co jest (✓, z nazwą pakietu), czego brakuje (✗) i do czego służy. Na dole gotowe
polecenie `sudo pacman -S --needed …` (i `yay -S …` dla pakietów z AUR). **Kopiuj polecenie** albo **Zainstaluj
w Konsoli** (otwiera Konsolę, hasło wpisujesz sam). Wszystkie programy są opcjonalne.

### Dziennik błędów

Gdy w programie wystąpi błąd, pojawia się okno **„Coś poszło nie tak”** – program działa dalej. **Kopiuj szczegóły**
kopiuje opis błędu razem z wersją programu, Pythona, Qt i systemu – wystarczy go wkleić przy zgłaszaniu.
Wszystkie błędy są zapisywane w `~/.cache/rav-commander/bledy.log` (**Pomoc → Dziennik błędów**: podgląd, kopiowanie,
czyszczenie). Ten sam błąd nie zasypuje okienkami – pokazuje się najwyżej raz na 30 sekund.

### Kopia i przywracanie ustawień

**Ustawienia → Zrób kopię ustawień (.zip)**: jeden plik z całym folderem `~/.config/rav-commander` – przyciski,
paski, sesje, serwery, emulatory, kolory, wtyczki, zakładki hex – i (do wyboru) miejscami KDE z lewego panelu.
Domyślnie `~/Dokumenty/rav-commander-ustawienia-RRRR-MM-DD.zip`.

**Przywróć ustawienia z kopii…**: pokazuje, co jest w pliku, zapisuje obecne ustawienia obok
(`~/.config/rav-commander-przed-przywroceniem-….zip`), przywraca i uruchamia program od nowa.

### Przywracanie po awarii

Program co 30 sekund zapamiętuje zakładki obu paneli. Jeśli się wysypie (albo komputer zgaśnie), przy następnym
starcie zapyta: **„Przywrócić zakładki z ostatniej pracy?”** – z listą folderów i ostatnim błędem z dziennika
w szczegółach. Wyłączenie pytania: `"crash_restore": false` w `config.json`.
