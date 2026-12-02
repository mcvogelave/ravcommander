# Rav Commander – notatki rozwojowe

To jest ściąga dla osoby (albo AI), która będzie kiedyś zmieniać program. Instrukcja obsługi jest
w `Rav-Commander-dokumentacja.pdf`, a tutaj masz opis, **jak program jest zbudowany i na co uważać**.

- Wersja: **1.5**, 2 grudnia 2026 (numer i data w `ravcommander/__init__.py`: `__version__`, `VERSION_DATE`)
- Kierownik projektu: McRav · Kodowanie: Klaudiusz (Claude, Anthropic)
- System docelowy: Garuda Linux (Arch), KDE Plasma, powłoka fish, ciemny motyw
- Język i biblioteki: Python 3 + PySide6 (Qt 6), bez innych zależności Pythona

## Jak zacząć pracę z kodem

```
cd ~/Projekty/ravcommander
./run.sh                    # uruchomienie (woła ravcommander/uruchom.sh)
python -m ravcommander      # to samo, ręcznie
```

- Ustawienia użytkownika: `~/.config/rav-commander/config.json`. Usunięcie pliku przywraca ustawienia domyślne.
- Instalacja jako pakiet: `packaging/arch/PKGBUILD` (`makepkg -si`; po zmianach podbij `pkgrel`). Jeden plik: `packaging/onefile/build-onefile.sh` (Nuitka, nie testowany na prawdziwej kompilacji).
- **Folder programu (`ravcommander/`) jest samowystarczalny** (od 1.21): `uruchom.sh` ładuje pakiet przez
  `importlib` pod nazwą `ravcommander` niezależnie od nazwy folderu (venv zapasowy w `~/.local/share/rav-commander/venv`),
  `zainstaluj.sh` pisze wpis do menu KDE, na pulpit i `Rav Commander.desktop` w folderze, ze ścieżką tam, gdzie folder
  leży (Exec w cudzysłowie, `kbuildsycoca6`). `run.sh` i `install-desktop.sh` w katalogu projektu tylko je wołają.
  McRav kopiuje do testów sam folder `ravcommander` (np. do `~/Programy`) – nic poza nim nie może być potrzebne.
  PDF z dokumentacją kopiujemy też do folderu programu (`_open_docs` szuka tam, potem katalog wyżej).
- Programy systemowe, z których korzysta Rav Commander (wszystkie opcjonalne, program podpowiada, czego brakuje):
  `sudo pacman -S pyside6 7zip zip zstd kio-fuse avahi udisks2 partitionmanager gparted`
- Szybki test bez okna: `QT_QPA_PLATFORM=offscreen python -c "..."`. Tak testowano wszystko podczas tworzenia.
  Przy testach ustaw `XDG_CONFIG_HOME` i `XDG_DATA_HOME` na katalog tymczasowy, żeby nie ruszać prawdziwej
  konfiguracji ani pliku miejsc KDE.

**Prośba McRava:** dokumentację zapisuj jako **PDF w katalogu projektu**. README.md jest źródłem PDF-a.
Po zmianach w programie zaktualizuj README.md, wygeneruj PDF ponownie i dopisz wpis w „Historii zmian” poniżej.

## Mapa plików (`ravcommander/`)

| Plik | Co robi |
|---|---|
| `__main__.py` | Start: polskie locale, ścieżki ikon (fallback breeze-dark), motyw, główne okno |
| `mainwindow.py` | Główne okno: oba panele, splitter, menu (Plik/Edycja/Widok/Przejdź/Narzędzia/Ustawienia/Pomoc), menu PPM, zapisywanie układu, `open_place()` |
| `filepanel.py` | Panel plików: pasek dysków, nawigacja, zakładki, widoki (szczegóły/ikony/zwarty), sortowanie, powiększenie, filtr, widok Sieć, nazwy dysków (`drive_name`) |
| `actions.py` | **Rejestr funkcji** (`@action`) – przyciski na dole, skróty, menu PPM i menu główne biorą funkcje stąd |
| `fnbuttons.py` | Siatka przycisków na dole (2–6 rzędów × 7), przeciąganie, własne polecenia fish |
| `topbar.py` | Górny pasek: ulubione programy, przełączniki, przyciski widoku L/P, przestawianie myszą |
| `viewmenu.py` | Rozwijane menu widoku (jak w Dolphinie) i „Uszereguj według” |
| `favorites.py` | Lewy panel: Miejsca, własne sekcje, Zdalne, Ostatnie, Urządzenia, Urządzenia wymienne; okna Dodaj/Edytuj miejsce i Właściwości |
| `places.py` | Dane dla lewego panelu: plik miejsc KDE, ostatnie pliki, lsblk/udisksctl, udziały sieciowe |
| `network.py` | Widok `remote:/` w panelu i montowanie adresów sieciowych (kio-fuse → gio) |
| `filterbar.py` | Pasek filtrowania pod listą plików |
| `fileops.py` | Kosz, usuwanie, stare synchroniczne `transfer` (już nieużywane przez F5/F6), `human_size` |
| `copyjob.py` | **Kopiowanie/przenoszenie w tle** (1.2): wątek `_Worker`, okno `CopyDialog` (postęp, prędkość, pauza, anuluj), `ConflictDialog`, `free_name` |
| `openwith.py` | **Otwieranie plików** (1.2): domyślny program z mimeapps.list, „Otwórz za pomocą”, okno „Inny program…”, `set_default` |
| `packer.py` | Pakowanie/rozpakowywanie (7z, zip, tar.*), części, hasła, SFX, okno pakowania; `Runner` z oknem `ProgressWin` |
| `archive.py` | **Archiwa jak foldery** (1.2): szkielet w `~/.cache/rav-commander/archives`, spis (7z l / tarfile), `extract`, `materialize`, `display`, `read_only` |
| `retro.py` | Obrazy dysków C64 (.d64/.d71/.d81) i Amigi (.adf/.hdf: OFS/FFS, PFS3, SFS, RDB) – spis i wypakowanie dla `archive.py` |
| `c64.py` | (1.3) Podgląd plików C64: detokenizacja BASIC V2, PETSCII → Unicode, katalog dyskietki jak `LOAD"$",8` |
| `emulators.py` | (1.3) „Uruchom w emulatorze”: VICE / FS-UAE / Amiberry, polecenia z configu `emulators` |
| `pathbar.py` | (1.3) Pasek ścieżki z okruszkami (`PathBar`) i historia folderów (Alt+↓) |
| `flatview.py` | (1.3) Płaska lista Ctrl+B (`FlatView`, spis `os.walk` w wątku, porcje przez sygnał) |
| `retroimg.py` | (1.3) IFF ILBM (HAM, EHB, 24-bit), IFF ANIM (ANIM5/ANIM7), TGA – w czystym Pythonie, wynik `QImage` |
| `retroaudio.py` | (1.3) SID i moduły: opis z nagłówka, `RetroAudioPage` gra przez sidplayfp / openmpt123 (QProcess) |
| `model3d.py` | (1.3) Obiekty 3D: opis z nagłówka (3DS, LWO, FBX, OBJ, STL, PLY, glTF, DAE), wykrywanie przeglądarek (też flatpaki), render przez F3D/Exhibit |
| `hexview.py` | (1.4) Hex: `HexData` (plik + zmiany w pamięci, czytanie blokami 64 KB, szukanie, zapis z .bak), widżet `HexView`, okno `HexEditor`, strona podglądu `HexPage` |
| `wtyczki.py` | (1.4) Wtyczki użytkownika: dekorator `polecenie`, API `RC` (po polsku), wczytywanie z `~/.config/rav-commander/wtyczki`, okno błędu, menu Narzędzia → Wtyczki |
| `wtyczki_przyklady/` | (1.4) Przykładowe wtyczki i `CZYTAJ-MNIE.txt` – kopiowane do folderu wtyczek (przykłady tylko przy pierwszym razie, CZYTAJ-MNIE zawsze) |
| `comparebar.py` | (1.4) Porównanie katalogów w panelach (Shift+F2): `compare()`, pasek `CompareBar`, kolory przez `FsModel.marks` |
| `dupes.py` | (1.4) Szukanie duplikatów: `find_duplicates` (rozmiar → 64 KB → BLAKE2), okno `DuplicatesDialog` |
| `disc.py` | (1.41) Obrazy płyt jak foldery: własny czytnik ISO 9660 (Rock Ridge, Joliet, wieloczęściowe pliki), sektory 2048/2352/2336, .cue, .nrg; wpięty przez `retro2.is_retro2` |
| `retro2.py` | (1.4) Kolejne formaty jak foldery: .lzx (unlzx), .dms (undms albo xdms → .adf), Atari .st/.msa (FAT12), ZX .tap/.tzx, obrazy HFS Maca; `macbinary()` |
| `retrowrite.py` | (1.4) **Zapis** obrazów: `D64` (BAM, przeplot 10), `AmigaWriter` (OFS/FFS, bitmapa, łańcuchy hash), `Image` (wspólne API, partycje RDB), `new_adf`/`new_d64`, `backup` |
| `archwrite.py` | (1.4) Zapis do ZIP/7z przez `7z a`/`7z d` (folder roboczy dla podfolderów), API jak `retrowrite.Image` |
| `servers.py` | (1.4) Serwery SFTP/FTP: config `servers`, okno `ServersDialog`, `connect` (kio-fuse → gio → sshfs) |
| `imagejob.py` | (1.4) Zapis z poziomu GUI: `copy_into` (F5/F6), `delete` (F8), `mkdir` (F7), pytania, kopia, okno postępu, odświeżenie paneli; `NewDiskDialog` |
| `disasm.py` | (1.5) Disassembler 6502 (z rozkazami nieoficjalnymi) i 68000 w czystym Pythonie; `detect` (PRG + SYS, hunki Amigi), `amiga_code_hunks` |
| `disasmview.py` | (1.5) `DisasmPanel` – lista rozkazów obok `HexView` (karta w edytorze, przycisk Disasm w `HexPage`) |
| `hexmarks.py` | (1.5) Zakładki hex: plik `hex-zakladki.json`, typy liczb `TYPES` + `decode`/`encode` (też BCD), `MarksPanel` |
| `cheatfinder.py` | (1.5) Szukacz wartości w zapisach gier: `search()` bez GUI, okno `CheatFinder`, `write_value` |
| `sectors.py` | (1.5) Widok sektorów .d64/.d71/.d81/.adf: `DiskMap` (geometria, BAM/bitmapa, właściciele sektorów), `SectorWindow` |
| `textdiff.py` | (1.5) Porównanie plików tekstowych: `align` (difflib + `_pair` dla bloków „replace”), `TextCompare` |
| `progresswin.py` | Okno postępu pakowania/rozpakowywania/otwierania archiwów (API jak QProgressDialog) |
| `pvcat.py` | `cat` z procentami na stderr – postęp rozpakowywania tar.* w potoku |
| `tools.py` | Szukaj plików, porównaj katalogi, SHA-256, zaznaczanie grup, lista skrótów (F1) |
| `rename.py` | Masowa zmiana nazw |
| `sync.py` | Synchronizacja katalogów |
| `imageconv.py` | Konwersja grafik |
| `settings.py` | Okno Opcji (zakładki: Operacje na plikach, Menu kontekstowe, Wygląd i terminal, Kolory i czcionki, Zakładki, Emulatory i 3D) |
| `config.py` | Wartości domyślne i migracje starych ustawień |
| `style.py` | Wbudowany ciemny motyw (kolory z configu `theme_colors`), czcionki, `apply_look(config)` |
| `preview.py` | Podgląd: `PreviewPane` (obraz / tekst / folder / PDF / DjVu / film i dźwięk / miniatura KDE), okno F3 `PreviewWindow` i widok „Podgląd” w panelu |
| `uruchom.sh`, `zainstaluj.sh` | Uruchamianie i wpis do menu KDE z miejsca, gdzie leży folder programu (1.21) |

## Najważniejsze mechanizmy

### Dodawanie nowej funkcji
W `actions.py`:
```python
@action("Moja funkcja", key="Ctrl+Alt+M", row=None, icon="system-run")
def moja_funkcja(win):
    paths = win.active.selected_paths()   # zaznaczone w aktywnym panelu
    target = win.other.path               # folder drugiego panelu
    ...
    win.refresh_panels()
```
- `row=0/1` dodaje przycisk do domyślnego układu na dole, `row=None` tworzy tylko skrót.
  Każdą funkcję można potem przypisać do przycisku (PPM na przycisku) i dodać do menu PPM (Opcje).
- `submenu=lambda win, menu: ...` sprawia, że w menu PPM funkcja pokazuje się jako podmenu
  (np. „Spakuj tutaj”, „Uszereguj według”).
- Jeśli funkcja zwraca `True`, fokus nie wraca na listę plików (potrzebne dla okien niemodalnych).
- Przed użyciem nowego skrótu sprawdź, czy nie jest już zajęty. Lista jest w Pomoc → Skróty klawiszowe.

### Model plików
`FilePanel.fs` to `QFileSystemModel`, a `FilePanel.model` to `SortProxy` (sortowanie: „..” na górze,
najpierw katalogi, naturalna kolejność nazw). Proxy **udaje API QFileSystemModel** (`fileName`, `filePath`,
`isDir`, `size`, `index(ścieżka)`, `setRootPath`), więc reszta kodu używa `panel.model` z indeksami widoku.
Nie mieszaj indeksów `fs` z indeksami `model`.

Filtrowanie działa przez `setRowHidden` na widokach, a nie przez proxy. `selected_paths()` pomija ukryte wiersze i „..”.

### Ustawienia
`Config` to słownik zapisywany od razu (`config.save()`). Nowe ustawienie dodajesz w `DEFAULTS`
w `config.py`. Migracje starszych wersji (np. stare menu PPM, stare klucze paska) też są w `config.py`
i w `topbar.normalize()`.

Ważniejsze klucze:
- `button_layout`, `button_rows`
- `context_menu` + `menu_rev`
- `top_bar`
- `left_*` / `right_*`: ścieżki, zakładki, widok, sortowanie, powiększenie, nawigacja
- `places` (miejsca tylko w RC), `custom_sections`
- `drives_view`, `drive_names`
- `pack_last`, `imgconv_last`, `recent_dirs`
- `theme_colors` (None = domyślne), `font`, `list_font` (tekst z `QFont.toString()`, "" = systemowa)
- `thumbnails`, `thumb_max_mb`, `drop_on_programs`, `preview_geometry`

### Wygląd (style.py)
Zawsze wołaj `apply_look(config)`, nie `apply_theme` z samym motywem – inaczej znikną własne kolory i czcionki.
Arkusz stylów ciemnego motywu powstaje z `make_stylesheet(colors)`; odcienie linii, ramek i przygaszonego tekstu
są wyliczane z tła i tekstu (`_mix`). Czcionka list plików to reguła CSS tylko dla `#FilePanel QTreeView/QListView`
(lewy panel jej nie dostaje). Systemowy styl, paleta i czcionka są zapamiętane w `app._rc_system` przy pierwszym wywołaniu.

### Miniatury (filepanel.py)
`FsModel.data(DecorationRole)` przy `thumbs_on` zwraca miniaturę z `FsModel._thumbs` (wspólny cache LRU,
klucz = ścieżka + mtime). Brakujące wczytuje `QThreadPool` (`_ThumbJob` → `load_thumbnail`), wynik wraca sygnałem
do wątku głównego, tam powstaje `QPixmap` (QPixmap tylko w wątku GUI!). Najpierw pamięć miniatur freedesktop
(`~/.cache/thumbnails/{x-large,large,normal}/md5(uri).png`, sprawdzany `Thumb::MTime`), potem `QImageReader` ze
`setScaledSize`. `thumbs_on` włącza `FilePanel.set_view` tylko w trybie „icons”; `setRootPath` czyści kolejkę.
Od 1.2: `data()` zwraca tylko gotową miniaturę z cache, a wczytanie zleca `RenameDelegate.paint` przez
`FsModel.request_thumb` – czyli tylko dla plików, które naprawdę widać. Widok ikon ma `setUniformItemSizes(True)`
(stała siatka), więc układanie listy nie pyta o ikonę każdego pliku. `FsModel.setIconProvider(None)`: wątek
QFileSystemModel nie pyta systemowego dostawcy ikon o każdy plik (ikony i tak bierzemy z MIME w `_icon`).

### Szybki podgląd (preview.py)
Jedno okno na główne okno (`win.preview`), F3 = `toggle()`. Okno ma `WA_ShowWithoutActivating` i po otwarciu
oddaje fokus panelowi, żeby strzałki zmieniały plik. Słucha `currentChanged` obu paneli, `path_changed`
i `set_active` (z opóźnieniem 80 ms).

### Upuszczanie na programy (topbar.py)
Przy `drop_on_programs` przyciski programów mają `setAcceptDrops(True)` i właściwość `rc_prog`; zdarzenia
przeciągania obsługuje `TopBar._drop_files` w `eventFilter` (przeciąganie przycisków paska ma własny MIME
i idzie dalej). `MainWindow.launch(prog, files)` rozumie `%F %U %f %u`, inne kody `%x` z plików .desktop pomija.

### Miejsca KDE
Wpisy „globalne” są w `~/.local/share/user-places.xbel`, czyli w tym samym pliku co Dolphin. Przed pierwszym
zapisem powstaje kopia `user-places.xbel.rc-backup`. Wpisy z `OnlyInApp` innego programu są pomijane.
Wpisy systemowe KDE mają angielskie tytuły, które tłumaczy `SYSTEM_TITLES` w `places.py`.

## Pułapki (warto pamiętać)

- **Nie otwieraj plików przez `QDesktopServices.openUrl`.** Na KDE Qt potrafi pójść przez portal XDG, który
  za każdym razem pyta „Czym otworzyć?” i nie pamięta wyboru (błąd z testów 1.1). Używaj `openwith.open_default`.
- **Ramka aktywnego panelu**: po zmianie właściwości `active` trzeba `unpolish/polish` **i** `update()`/`repaint()`,
  inaczej Qt rysuje ją dopiero przy innym odświeżeniu okna (nawet po kilkunastu sekundach). Panel jest też
  aktywowany filtrem zdarzeń aplikacji (`MainWindow.eventFilter`) przy każdym kliknięciu w jego obszar.
- **Jeden delegat na jeden widok.** `RenameDelegate` musi być osobny dla details/icons/compact, bo sygnał
  `commitData` wspólnego delegata trafia do wszystkich widoków („editor does not belong to this view”).
- **Enter w edytorze nazwy** przechodzi dalej do widoku (Qt zamyka edytor w kolejce). `_KeysMixin` sprawdza
  `EditingState`, inaczej Enter po zmianie nazwy otwierał plik.
- **Kopiowanie w wątku**: `_Worker` nie dotyka widżetów. Wszystko idzie sygnałami z `Qt.QueuedConnection`,
  a pytanie o konflikt czeka na `threading.Event`. Anulowanie usuwa niedokończony plik.
- **Nazwy dysków**: lsblk pytamy o `MOUNTPOINTS` (lista; stare `MOUNTPOINT` jako zapas). Katalog montowania
  z numerem (UUID) nie jest nazwą – wtedy „Dysk 931,5 GB”. Własne nazwy: `drive_aliases` w configu, klucz `uuid:…`
  albo `mount:/ścieżka`, wpisywane do `DRIVE_NAMES["aliases"]`.
- **Wydajność dużych folderów** (1.2): nie licz niczego po wszystkich wierszach przy każdym zdarzeniu.
  Pasek pod listą liczy z `os.scandir` (z opóźnieniem 40–150 ms), `apply_filter` bez filtra nic nie przegląda,
  ukryte widoki ikon dostają `setRootIndex` dopiero przy pokazaniu, a przed zmianą folderu czyścimy zaznaczenie
  i `invalidate()` proxy – inaczej Qt sortował od nowa stary, duży folder. Przy Qt z ICU (Arch) sortuje sam
  QFileSystemModel w C++ (`NATIVE_SORT`, tylko rosnąco + najpierw katalogi); w innym przypadku `lessThan` w Pythonie.
- **Przyciski między paskami**: jeden MIME `application/x-ravcommander-button` („pasek|indeks|klucz”).
  Ruch zapisuje `MainWindow.queue_button_move`, a paski przebudowuje `apply_button_moves` dopiero po `QDrag.exec()`.
  Na górnym pasku przyciski nawigacji mają klucze `nav:back` itd. (działają na aktywny panel).
- **Uruchamianie plików**: `openwith.try_execute` (ELF, AppImage, .desktop, skrypty z `#!`) przed `kde-open`,
  bo KIO odmawia uruchamiania plików wykonywalnych.
- **Archiwa jak foldery** (`archive.py`): panel pokazuje „szkielet” w `~/.cache/rav-commander/archives/<klucz>/<nazwa>/`
  (foldery + puste pliki rzadkie o prawdziwym rozmiarze i dacie, prawa 555/444; klucz = md5 ścieżki, rozmiaru
  i mtime archiwum; `meta.json` obok). Pliki szkieletu są PUSTE: każda operacja czytająca zawartość musi przejść
  przez `archive.materialize` (otwieranie, podgląd) albo `copyjob.start` (wypakowanie w `_Worker._unpack`).
  Przeciąganie i schowek z archiwum używają tylko MIME `application/x-ravcommander-archive` (bez `file://`),
  żeby inne programy nie dostały pustych plików. Zapisy w archiwum blokuje `archive.read_only`
  (copyjob, fileops.delete, zmiana nazwy, tworzenie, packer). Do configu zapisujemy ścieżki „wirtualne”
  (`archive.display`), `set_path` umie je otworzyć (`split_virtual`). `cleanup()` przy starcie usuwa szkielety
  starsze niż 3 dni. 7z wypakowuje z `-spd` (bez wildcardów) i `--`; tar.* przez `tarfile` w trybie strumieniowym
  (`r|*`, tar.zst przez `zstd -dc`), z filtrem `data`.
- **„..” na górze przy sortowaniu natywnym**: QFileSystemModel nie wyróżnia „..”, a kolator stawia „!”, „_”, „-”
  przed „.”. `SortProxy.check_folder` przed wejściem do folderu sprawdza nazwy katalogów i w takim folderze
  sortuje w Pythonie (`python_here`). Natywnie tylko kolumny 0–2 (po dacie „..” wypadałoby w środku).
- **Panel w trybie „Podgląd”** nie może być aktywny: `MainWindow.set_active` przekierowuje na drugi panel,
  `FilePanel.view` zwraca wtedy `details` (żeby reszta kodu działała na liście).
- **Qt kopiuje słowniki** zapisane w `tabData` itp. Stan zakładek trzymamy w słowniku Pythona pod kluczem-id.
- **Nie usuwaj widgetów w trakcie `QDrag.exec()`** (pętla zdarzeń w środku). Przebudowuj pasek dopiero po zakończeniu przeciągania (wzorzec `_pending` w `topbar.py`).
- **`QProgressDialog.close()` emituje `canceled`**. Przed zamknięciem odłącz sygnał, inaczej „Anuluj” usunie gotowe archiwum (`packer.Runner._close_dialog`).
- **`QFile.moveToTrash`** zwraca czasem `bool`, a czasem krotkę. Obsługujemy oba przypadki.
- **Widok ikon i `setUniformItemSizes`**: Qt bierze rozmiar komórki z pierwszego elementu („..”). Gdy policzył go bez
  ikony, wszystkie komórki miały jedną linię wysokości i ikona zasłaniała nazwę (błąd 1.2). Od 1.21
  `RenameDelegate.sizeHint` w trybie ikon zwraca rozmiar siatki, a siatka ma miejsce na ikonę i 2 linie tekstu.
- **Ctrl+kółko**: myszy o wysokiej rozdzielczości i touchpady wysyłają wiele zdarzeń po kilkanaście jednostek.
  `_KeysMixin.wheelEvent` sumuje `angleDelta` do 120 i po każdym stopniu blokuje kolejny na 150 ms.
- **PFS3** (`retro._PfsFS`, 1.3): wszystkie numery bloków to sektory (512 B albo `SizeBlock` z DosEnvec) od początku
  partycji; bloki zarezerwowane mają `reserved_blksize` bajtów (zwykle 1024) i czyta się je od podanego sektora.
  Rootblock w sektorze 2 (opcje na +4, `reserved_blksize` na +64, rozszerzenie na +88, indeksy anod na +116).
  Anoda: (clustersize, blocknr, next), 12 B, w bloku „AB” od +16. Numer anody: przy `MODE_SPLITTED_ANODES` (2)
  seqnr = nr>>16, offset = nr&0xFFFF, inaczej dzielenie przez liczbę anod w bloku. Przy `MODE_SUPERINDEX` (128)
  indeksy idą przez blok „SB” z `superindex[]` (+64 w bloku „EX”). Katalog główny = anoda 5; bloki „DB” mają
  20 B nagłówka, wpis: next, type, anode, fsize, data, prot, nlength, nazwa. Źródło: pfs3aio `pfs3disk.h`.
- **SFS** (`retro._SfsFS`, 1.3): rootblock w bloku 0 (`SFS\0`, rozmiar bloku na +52, kontener obiektu głównego +104,
  korzeń drzewa zakresów +108). Kontener „OBJC”: 24 B nagłówka, potem obiekty (25 B + nazwa\0 + komentarz\0,
  wyrównanie do 2), następny kontener na +16. Dane pliku: pierwszy blok w obiekcie, dalej zakresy z drzewa B+
  „BNDC” (liść: key, next, prev, blocks – 14 B). Ukryte obiekty (kosz `.recycled`) i dowiązania pomijamy.
  Źródło: AROS `rom/filesys/SFS/FS`. Oba systemy sprawdzone na obrazach z `testy/mkimg.py` (zrobionych wg tych struktur)
  w RDB z `rdbtool` – **warto sprawdzić na prawdziwym dysku z WinUAE**.
- **Podgląd C64** (`c64.py`): PRG uznajemy za BASIC, gdy adres ładowania to $0801 (albo inne typowe początki BASIC-a)
  i łańcuch wskaźników linii jest spójny. Wewnątrz cudzysłowów nie ma tokenów (tak jak w LIST), poza nimi bajty
  $80–$CB to tokeny. Strona `C64Page` w `preview.py` tworzona przy pierwszym pliku C64.
- **Okruszki**: `FilePanel.path_edit` (QLineEdit) zostaje – wszystko dalej pisze do niego `setText`, a `PathBar`
  przebudowuje okruszki z jego tekstu. W NavBar pod kluczem „path” stoi teraz `path_bar`. Ctrl+L (`_goto`) woła
  `path_bar.edit_mode()`. W archiwach pasek pokazuje ścieżkę „wirtualną”, a `PathBar._real` zamienia ją na
  szkielet w pamięci podręcznej przy listowaniu podfolderów. Stare przyciski przed `deleteLater()` trzeba ukryć,
  inaczej nakładają się na nowe do następnego obiegu pętli zdarzeń.
- **Zaznaczenie w widokach listy** (1.3): wspólny selection model, a widoki ikon/zwarty zaznaczają tylko kolumnę 0.
  `selectedRows(0)` w widoku szczegółów zwraca wiersze tylko przy pełnym zaznaczeniu wiersza – stąd usuwanie
  „tylko pierwszego”. Zawsze używać `FilePanel.sel_rows()` (zbiera unikalne wiersze z `selectedIndexes()`).
- **Miniatury KDE** (1.3): KIO liczy md5 z `QUrl.toString()` (ładna forma, polskie litery i spacje niezakodowane),
  a nie z `toEncoded()`. `load_thumbnail` próbuje trzech wariantów URI i katalogu `xx-large`. Brakujące miniatury
  filmów robi `ffmpegthumbnailer` (`_external_thumb`), zapis jak freedesktop; nieudane próby czekają 30 s (`_misses`).
- **Meta+klik**: KWin może przechwycić Meta+klik (przesuwanie okna). Dlatego działa też Ctrl+Alt+klik.
- **Podgląd tylko jeden**: `MainWindow.preview_in_other` i `view_file` zamykają drugi podgląd; panel w trybie
  podglądu odrzuca upuszczanie i F5/F6 (`actions._other_is_preview`), pasek zakładek chowa `_tabs_wanted`.
- **Flatpak w podglądzie 3D**: przeglądarka dostaje plik przez `flatpak run --file-forwarding ID @@ plik @@`,
  render – przez `--filesystem=folder:ro --filesystem=~/.cache/rav-commander/3d`. Exhibit (flatpak) próbujemy
  najpierw jako `--command=f3d`, potem `--command=python3` ze skryptem `model3d._PY_RENDER` (F3D 2.x i 3.x).
  Bez ekranu (X/Wayland) f3d się wywraca – w testach `xvfb-run`.
- **QListView z Movement=Static wyłącza drag&drop** (sam robi `setDragEnabled(False)` i
  `viewport().setAcceptDrops(False)`). Dlatego `IconsView._dnd_on()` włącza je z powrotem (showEvent,
  setMovement, setViewMode). Bez tego do panelu w widoku Ikony/Zwarty nie dało się nic upuścić ani z niego przeciągnąć.
- **djvulibre nie zna „--”**: do `ddjvu`/`djvused` podajemy ścieżkę bezwzględną (nazwa nie zacznie się od „-”).
- Breeze ignoruje część stylów przycisków. Ramki pustych przycisków są więc rysowane ręcznie w `paintEvent`.
- Przy zmianie szerokości okna wszystkie paski muszą mieć minimalną szerokość 0 albo przewijanie (DriveScroll/TabScroll), inaczej okno „skacze” i potrafi uciec na drugi monitor.
- Długie operacje (szukanie, sumy, konwersja, rozpakowywanie) idą małymi porcjami przez `QTimer` albo `QProcess`, żeby okno nie zamarzało.
- Garuda montuje podwolumeny btrfs (/home, /var/cache …) jako osobne „dyski”. Ukrywa je „Widok skrócony” w Urządzeniach.

- **Wtyczki** (1.4): `wtyczki.load_all()` woła `MainWindow._build_fn_buttons` PRZED tworzeniem QAction, więc funkcje
  wtyczek (`Action` z id `wt:plik:funkcja`, `row=None`) są zwykłymi akcjami: przyciski, menu PPM, F1. Przeładowanie
  (`wtyczki.reload` → `MainWindow.rebuild_plugin_actions`) usuwa stare `wt:*` z `ACTIONS` i `qactions` i tworzy nowe.
  `fnbuttons.normalize` zostawia id `wt:*` nawet bez wtyczki (przycisk pokazuje „(?)”), żeby błąd w pliku nie kasował
  układu przycisków. Wtyczka dostaje `polecenie` i `RC` wstrzyknięte do przestrzeni nazw modułu (nie musi nic importować).
  Moduł ładowany jako `rc_wtyczka_<nazwa>` przez `importlib.util.spec_from_file_location`. Wyjątki z funkcji łapie
  `_wrap` i pokazuje `show_error` (traceback + linia z plikiem wtyczki). API `RC` ma być proste – McRav uczy się
  Pythona; nowe rzeczy dopisuj po polsku, z opisem w docstringu i w `wtyczki_przyklady/CZYTAJ-MNIE.txt`.
- **Hex** (1.4): `HexView` nie trzyma całego pliku – `HexData.read` czyta bloki 64 KB (cache do 64 bloków) i nakłada
  `edits`. Pasek przewijania liczy wiersze (int32 → do 32 GB). Edycja tylko nadpisuje (bez wstawiania). Zapis:
  `shutil.copy2` do `.bak`, potem `r+b` i `seek/write` tylko zmienionych bajtów. W podglądzie (`PreviewPane._show_hex`)
  hex jest ostatnią deską ratunku: plik bez miniatury i bez znanego formatu; `hex_mode` (przycisk Hex) wymusza hex.
  Porównanie (`HexCompare`, akcja `hex_compare` Ctrl+Shift+F3; `hex_editor` przy 2 plikach też je otwiera):
  `HexView.compare` = HexData drugiego pliku, `paintEvent` czyta ten sam zakres z obu i maluje różne bajty;
  `rows()` liczy z większego pliku, żeby przewijanie było wspólne. `next_diff`/`diff_runs` porównują porcjami po 1 MB
  (równe porcje pomijane od razu). Kursor drugiego widoku ustawiany bez `set_cursor` (flaga `_sync`), pozycja w `_pos`.
  Klawisze F3/Shift+F3/Ctrl+F/Ctrl+G są skrótami okna edytora (osobne okno, nie zderzają się z F3 głównego okna).
- **Porównanie w panelach** (1.4): `FsModel.marks` (pełna ścieżka → rodzaj) i `data()` dla `BackgroundRole`/`ForegroundRole`.
  Liczenie w wątku (`threading` + sygnał), numer pokolenia `_gen` odrzuca spóźnione wyniki. Pasek wstawiany do layoutu
  centralnego widżetu pod splitterem. Zmiana folderu w którymkolwiek panelu kończy porównanie (`path_changed`), ale
  odświeżenie tego samego folderu nie. Kopiowanie: `copyjob.start(..., policy=REPLACE_OLDER)`.
- **Kolejka kopiowania** (1.4, config `copy_queue`): `copyjob.start` tworzy `CopyDialog(queued=True)`, gdy jakaś operacja
  jeszcze trwa; wątek startuje w `start_now()`. `_next_in_queue(win)` po `_finished`/anulowaniu uruchamia następną.
  Okna z kolejki są widoczne od razu (z „Start od razu”).

- **Zapis do obrazów** (1.4): `copyjob.start`, `fileops.delete` i `actions._create_new(folder=True)` najpierw pytają
  `imagejob.target(path)` (obraz .adf/.d64/.hdf, do którego umiemy pisać). Praca w wątku przez
  `archive.run_with_progress`; `retrowrite.Image` otwiera plik, `close()` zapisuje (d64 w całości przez tmp + `os.replace`,
  adf/hdf na miejscu + bitmapa), `abort()` porzuca. Po zapisie zmienia się mtime obrazu → nowy klucz szkieletu
  w `archive._key`, dlatego `imagejob._refresh` wchodzi do obrazu od nowa (`set_path(archive.display(...))`).
  .hdf: zawsze osobne ostrzeżenie, bez kopii. Pisać umiemy tylko DOS0–DOS3 (OFS/FFS, bez dircache).
  Test zgodności: `xdftool obraz.adf fsck` (amitools; RDB: `xdftool x.hdf open part=DH0 + fsck`).
- **Zapis do ZIP/7z** (1.4): `imagejob._kind/_open/_reason` wybierają `archwrite.ArchiveImage` albo `retrowrite.Image`
  – reszta (pytania, okno postępu, odświeżenie szkieletu) wspólna. ZIP: `-mcu=on` (UTF-8 w nazwach).
  Usuwanie: `7z d -r- rel rel/*`. Zaszyfrowanych (meta `encrypted`) nie zmieniamy. Kopia zapasowa niepotrzebna
  (7z pisze do `.tmp` i podmienia; po Anuluj kasujemy `archiwum.tmp*`). Config `confirm_archive_write`.
- **Serwery** (1.4): okno zapisuje config `servers` przy każdej zmianie pola. sshfs montuje w
  `~/.cache/rav-commander/serwery/<nazwa>` (BatchMode → hasło przez `password_stdin`), rozłączanie `fusermount3 -u`.
  Skrót Ctrl+Shift+N (Ctrl+Shift+S jest zajęty przez „Zapisz układ”).
- **AUR**: `packaging/aur` (PKGBUILD z tagiem v$pkgver, `.SRCINFO`, `zrob-wydanie.sh`, CZYTAJ-MNIE). `packaging/arch`
  zostaje do lokalnej instalacji z folderu projektu. Optdepends w obu plikach trzymać takie same.
- **Ikony .info** (`retroimg.load_icon`): PNG (OS4) → GlowIcons (chunk FORM ICON/IMAG, RLE) → klasyczna planarna
  (NewIcons z ToolTypes „IM1=” nie są dekodowane – pomysł na później); kolor 0 przezroczysty. Miniatury w `load_thumbnail`.
- **Edytor hex 1.5**: po prawej `QTabWidget` (config `hex_side_tab`) z `MarksPanel` i `DisasmPanel`; oba słuchają
  `HexView.cursor_moved`/`changed`. `HexView.marks` (podkreślenie zakładek) i `HexView.region` (lekkie tło, np. bieżący
  sektor) rysuje `paintEvent`. Zakładki kluczowane `os.path.realpath`. `DisasmPanel` dekoduje tylko 300 rozkazów od kursora
  (`COUNT`) i przelicza listę, gdy kursor wyjdzie poza nią (flaga `_own_move`, żeby klik w liście nie robił pętli).
  Adres w disasm = baza + przesunięcie w pliku; dla PRG baza = adres ładowania − 2, dla Amigi = −(początek hunka).
- **Szukacz wartości**: plik z warunkiem „=” to kotwica – kandydaci z `bytes.find` wzoru liczby, potem filtr w Pythonie.
  Bez żadnego „=” sprawdzane są wszystkie przesunięcia (wolniej; pliki do 64 MB). „Zawężanie” = `only` (lista
  (adres, typ, delta) z poprzedniego wyniku). Delta −1 = „o 1 mniej”.
- **Sektory**: C64 – geometria i łańcuchy z `retro._Cbm`, BAM d64 18/0 (+4·t), d71 strona 2 w 53/0 (3 B na ścieżkę),
  d81 40/1 i 40/2 (6 B na ścieżkę od 0x10). Amiga – `retro._AmigaFS` na `BytesIO`, bitmapa z rootblocka (+ bloki
  rozszerzeń), bloki pliku jak `AmigaWriter._file_blocks`. Edycja to zwykły `HexData` na całym obrazie (zapis z .bak);
  mapa nie odświeża się po zapisie (trzeba otworzyć okno ponownie).
- **Porównanie tekstów**: wiersze wyrównane w jednym `QPlainTextEdit` na stronę (puste wiersze-wypełniacze, numery
  w `DiffEdit.numbers`, `None` = wypełniacz). Kolory przez `ExtraSelection` (FullWidthSelection), znaki w wierszu przez
  drugi `SequenceMatcher`. Przewijanie obu stron połączone sygnałami pasków. Przenoszenie zmiany = podmiana fragmentu
  listy wierszy i `rebuild()`.
- **Podgląd z wtyczek**: `@podglad(*wzorce)` zbiera `_collect_prev` jak `@polecenie`; `LOADED[plik]["previews"]`.
  `PreviewPane._show_plugin` jest wołane zaraz po `hex_mode` (przed wszystkimi wbudowanymi podglądami), gdy jakakolwiek
  wtyczka ma podgląd. Wyjątek nie otwiera okna (F3 zmienia się przy każdym ruchu kursora) – `run_preview` buduje
  stronę z tracebackiem. Przykłady: `install_examples` pamięta podane przykłady w `.przyklady` (stary folder z 1.4 →
  przyjmujemy, że przykłady 1–5 już były), więc nowe dochodzą, a skasowane nie wracają.
- **MacBinary** (config `hfs_macbinary`, globalna flaga `retro.HFS_MACBINARY` ustawiana w `MainWindow.__init__`
  i w Opcjach) – wchodzi do klucza szkieletu („|mb”), żeby po przełączeniu nie pokazywać starego spisu.

## Publikacja na GitHubie (decyzja McRava 2.12.2026: przy wersji 1.5)

McRav chce udostępnić program innym. Konto GitHub: **mcvogelave** (na tym koncie są też prywatne repozytoria
McRava – zostają prywatne, nie ruszać). Planowane repozytorium: `github.com/mcvogelave/ravcommander`, publiczne,
licencja GPL-3.0 (plik `LICENSE`), podpis w commitach: `rav <mcvogelave@users.noreply.github.com>`.

- Przegląd prywatności (2.12.2026): w kodzie nie ma haseł, adresów e-mail ani ścieżek z domu McRava
  (ścieżki z katalogu domowego usunięte z README i pliku .desktop). Zrzuty ekranu są z maszyny testowej.
- **Nie wysyłać** (jest w `.gitignore`): `referencje/` (zrzuty innych programów z komputera McRava),
  `ravcommander.zip`, kopie `*-kopia-*`, wyniki budowania pakietów.
- **Przed publikacją wymienić ikonę** `assets/peponerd2.png`: nie jest McRava (z darmowej strony z ikonami), a Pepe jest chroniony prawem autorskim Matta Furie. Decyzja McRava 2.12: publiczna wersja (GitHub, AUR) dostaje własną, darmową ikonę, a u McRava zostaje Pepe. Przy 1.5: nowa ikona jako domyślna, program używa `peponerd2.png`, gdy ten plik jest (tylko lokalnie, w `.gitignore`).
- **Opublikowane 2.12.2026**: https://github.com/mcvogelave/ravcommander (gałąź `main`, tag `v1.5`). Kod jest teraz
  w gicie w `~/Projekty/ravcommander` – po zmianach commit (podpis rav, adres noreply) i `git push`.
  AUR: PKGBUILD z prawdziwą sumą sha256 i `.SRCINFO` są w `packaging/aur` (pakiet zbudowany próbnie);
  wysyłka czeka na konto McRava w AUR z kluczem SSH (`packaging/aur/CZYTAJ-MNIE.md`, kroki 3–4).

## Pomysły na przyszłość (niezrobione)

### Pomysły na wersję 1.6 (zaproponowane 2.12.2026, czekają na wybór McRava)

1. Disassembler całego pliku do .asm z etykietami (do 64tass / vasm).
2. Sektory: odświeżanie mapy po zapisie, poprawianie sum kontrolnych bloków Amigi.
3. Porównanie tekstów z porównania katalogów (dwuklik na różniącym się pliku przy Shift+F2).
4. Szukacz wartości na zrzutach pamięci emulatora (VICE, Amiberry).
5. Podgląd bajtów w hex jako sprite’y C64 (24×21) i znaki 8×8.
6. Sprawdzanie nowej wersji na GitHubie.
7. Wysłanie pakietu do AUR (rejestracja w AUR była 2.12.2026 zamknięta).

### Plan na wersję 1.5 (pomysły zaakceptowane przez McRava 2.12.2026 „na przyszłość”) – zrobione 2.12.2026

1. Szukacz wartości w zapisach gier (cheat finder): „było 3, jest 2” dla 2–3 zapisów, zostają pasujące adresy.
2. Zakładki w edytorze hex: nazwane adresy zapamiętane dla pliku (np. „życia = 0x123”).
3. Disassembler 6502 i 68000 w podglądzie hex (programy C64 i Amigi).
4. Widok sektorów dyskietki (ścieżka/sektor) dla .d64/.adf i edycja sektorów.
5. Porównanie plików tekstowych obok siebie (kolory jak w Kompare).
6. Wtyczki z własną stroną podglądu F3 (formaty McRava w Pythonie).

**Zrobione 2.12.2026: etap 1 – 1, 2, 3 (hex); etap 2 – 4, 5, 6.** Czeka na testy McRava i publikację.
Pomysły na dalej: disassembler całego pliku do pliku .asm z etykietami, odświeżanie mapy sektorów po zapisie,
poprawianie sum kontrolnych bloków Amigi przy edycji sektorów, porównanie tekstów prosto z porównania katalogów (Shift+F2).

### Plan na wersję 1.4 (zatwierdzony przez McRava 1.12.2026)

Retro:
1. Zapis na obrazy: pliki na .d64/.adf, nowa pusta dyskietka; na .hdf tylko po wyraźnym potwierdzeniu
   (McRav nie chce przypadkiem psuć gotowych dysków – domyślnie obrazy zostają tylko do odczytu).
2. Ikony Amigi `.info` jako miniatury, dźwięki IFF 8SVX w podglądzie.
3. Archiwa Amigi .lha/.lzx/.dms jak foldery; Atari .st, ZX .tap/.tzx, dyskietki Maca.
4. Eksport plików z HFS jako MacBinary (dane + zasoby w jednym pliku).

Codzienna praca:
5. Wtyczki w Pythonie z przykładami do nauki (McRav uczy się Pythona).
6. Porównywanie katalogów: różnice w obu panelach + synchronizacja jednym przyciskiem.
7. Kolejka kopiowania.
8. Zapis do ZIP/7z jak do folderu.
9. **Podgląd hex pod F3 i edytor hex** (McRav miał to już w planach – edytor do przemyślenia: nadpisywanie bajtów,
   szukanie hex/tekst, kopia zapasowa przed zapisem).
10. Szukanie duplikatów.
11. Panel SFTP/FTP.
12. Pakiet w AUR.

### Plan na wersję 1.3 (zatwierdzony przez McRava 30.11.2026, w tej kolejności)

Retro (emulatory):
1. Partycje **PFS3 i SFS** na dyskach HDF (dziś pusty folder „nieobsługiwany”, `retro._amiga_volumes`).
2. **Podgląd plików C64 pod F3**: PRG jako listing BASIC-a (detokenizacja), SEQ jako tekst PETSCII,
   katalog dyskietki jak `LOAD"$",8`.
3. **Uruchom w emulatorze** z PPM: VICE dla .d64/.prg, FS-UAE/WinUAE dla .adf/.hdf (model w opcjach).
4. **Zapis do obrazów**: pliki na .d64/.adf, nowa pusta dyskietka, kopiowanie do partycji HDF.
5. Kolejne formaty: .t64, .crt, .dms, .lha, .atr (Atari), .tzx/.tap (ZX Spectrum).

Codzienna praca:
6. Zapis w archiwach ZIP/7z (wrzucanie, usuwanie plików jak w folderze).
7. Pasek „okruszków” w ścieżce (klikalne foldery, strzałka z podfolderami jak w Dolphinie).
8. Historia folderów i skróty pod Alt+↓ (jak w Total Commanderze).
9. Lepsze porównywanie katalogów: zaznaczanie różnic w obu panelach + synchronizacja jednym przyciskiem.
10. Kolejka kopiowania (operacje jedna po drugiej zamiast równolegle).

Na później:
11. Wtyczki w Pythonie (`~/.config/rav-commander/scripts/`) – nadal zapytać McRava przed budową.
12. Pakiet w AUR (instalacja i aktualizacje przez `yay`).

**Zrobione 2.12.2026 (etap 1 wersji 1.4): 5 (wtyczki), 6 (porównanie w panelach), 7 (kolejka), 9 (hex podgląd + edytor),
10 (duplikaty).** **Etap 2 (2.12.2026): 1–4 (retro).** **Etap 3 (2.12.2026): 8, 11, 12 (AUR przygotowany – wysłanie czeka na publiczne repozytorium i licencję).** Plan 1.4 skończony.

Sugerowany start 1.3: punkty 1–3, potem 7 i 8. **Zrobione 1.12.2026: 1, 2, 3, 7, 8.** Zostały: 4, 5, 6, 9, 10 (i 11–12 na później).

**Wtyczki w Pythonie (punkt 11): McRav 1.12.2026 zdecydował – robimy w następnej wersji.** Uczy się Pythona
i wtyczki mają być miejscem na jego próby, więc API ma być proste i dobrze opisane (przykładowe wtyczki z komentarzami).

- (Szerokość lewego panelu: McRav 30.11 uznał, że obecne przesuwanie wystarcza – nie robić bez prośby.)

## Historia zmian (29.11–2.12.2026, wersje 1.0–1.5)

1. Prototyp: dwa panele, panel ulubionych, górny pasek, 2 rzędy przycisków, ikona peponerd2, motyw systemowy/ciemny.
2. Poprawka skakania okna przy zmianie szerokości. Skrót na pulpit.
3. Przeciąganie między panelami (kopiowanie, z Shift przenoszenie), ostrzeżenie o nadpisaniu, menu PPM edytowalne w Opcjach.
4. Filtrowanie pod listą (glob/tekst/regex, Aa, kłódka).
5. Przyciski na dole: przestawianie myszą, 2–6 rzędów, własne skrypty fish. Pasek „Komunikaty systemowe”.
6. Pasek dysków przewijany kółkiem i przeciąganiem, osobno L/P. Przestawianie elementów górnego paska i separatory.
7. Kolumny jak splitter. Przycisk 50/50. Przestawianie paska nawigacji.
8. Zakładki (osobno L/P, + przy ostatniej, zamknięcie ostatniej chowa pasek). Zapamiętaj układ.
9. Pakowanie z PPM: Spakuj tutaj (ZIP/7z/tar.gz), Spakuj i podziel (9 MB Discord, 4 GB FAT32, okno z hasłem, SFX…). Rozpakowywanie części i haseł.
10. Menu widoku jak w Dolphinie (Ikony/Zwarty/Szczegóły, powiększenie, sortowanie) i „Uszereguj według” w PPM.
11. Lewy panel jak w Dolphinie: miejsca z KDE, Sieć, Ostatnie, Urządzenia wymienne z ⏏, Dodaj/Edytuj miejsce (globalnie albo tylko RC), Właściwości, karty aktywna/nieaktywna.
12. Sieć w panelu (kio-fuse/gio, Avahi). Urządzenia: widok pełny/skrócony, Menedżer partycji, GParted, Odepnij. Własne sekcje.
13. Menu główne: Plik/Edycja/Przejdź/Narzędzia/Pomoc, szukanie, porównanie, SHA-256, skróty F1.
14. Masowa zmiana nazw, synchronizacja katalogów, konwersja grafik. O programie (wersja 1.0).
15. Jednolite nazwy dysków + Widok → Nazwy dysków (nazwa/ścieżka/urządzenie/UUID). Te notatki.
16. Pakiet pacmana (PKGBUILD) i skrypt wersji jednoplikowej (Nuitka).
17. **Wersja 1.1.** Opcje → Kolory i czcionki: 6 kolorów wbudowanego ciemnego motywu, czcionka programu i list plików.
    Miniatury obrazów w widoku ikon (w tle, plus pamięć miniatur KDE). Upuszczanie plików na ulubione programy
    (opcja, `%F/%U/%f/%u`). F3 = szybki podgląd w osobnym okienku (obraz, tekst, folder, miniatura).
    Właściwości w menu PPM plików i folderów (migracja `menu_rev` 3), na dyskach w pasku dysków i na zakładkach.
18. **Wersja 1.2** (30.11.2026, poprawki po testach McRava + nowości).
    Poprawki: ramka aktywnego panelu od razu (`update()` + aktywacja kliknięciem w dowolne miejsce panelu);
    otwieranie plików domyślnym programem z mimeapps.list zamiast portalu (nowy `openwith.py`, PPM „Otwórz za pomocą”,
    okno „Inny program…” z „Zawsze otwieraj”); nazwy dysków bez etykiety („Dysk 931,5 GB”), `MOUNTPOINTS` w lsblk,
    własne nazwy dysków tylko w RC (`drive_aliases`). Nowe: filtr paska dysków (`drivebar_view`), PPM „Utwórz nowy”
    (+ Szablony), zmiana nazwy kliknięciem/F2 (`RenameDelegate`), okno kopiowania w tle (`copyjob.py`: postęp, prędkość,
    pauza, anuluj, konflikty z propozycją nazwy), Dolphin `%P` (migracja `menu_rev` 4), informacja o pliku pod kursorem
    (`hover_info`), rozmiar folderu spacją i „Oblicz rozmiar” (Alt+Shift+Enter), przestawianie wpisów lewego panelu
    myszą (`places_order`, sekcje własne), gotowe zestawy kolorów (`style.PRESETS`).
19. **Wersja 1.2, część 2** (30.11.2026). Uruchamianie programów/AppImage/.desktop/skryptów dwuklikiem (`try_execute`),
    szybsze wchodzenie do dużych folderów (sortowanie natywne przy ICU, liczniki z `os.scandir`, bez pełnych pętli),
    przyciski przeciągane między górnym paskiem a paskami ścieżki (`NavBar` z fabryką przycisków, `nav:*` na górze),
    przewijany górny pasek (`TopScroll`), widok „Podgląd” w panelu (Ctrl+4, `PreviewPane`), podgląd PDF (QtPdf albo
    pdftoppm) i filmów/dźwięku (QtMultimedia).
20. **Poprawki po testach 1.2** (30.11.2026). Przestawianie myszą wpisów we wszystkich sekcjach lewego panelu
    (Zdalne, Ostatnie, Urządzenia, Urządzenia wymienne; kolejność w `section_order`, klucze `entry_key`, sortowanie
    po zbudowaniu sekcji w `_apply_order`; Miejsca dalej w `places_order`). Nazwy plików od razu, miniatury
    doczytywane tylko dla widocznych plików (`request_thumb` z delegata, stała siatka ikon, bez dostawcy ikon
    w wątku listowania). Kliknięcie w pasek filmu/muzyki przeskakuje w to miejsce (`JumpSlider` w preview.py).
21. **Archiwa jak foldery** (30.11.2026). `archive.py` (szkielet + wypakowywanie na żądanie), kopiowanie z archiwum
    w oknie kopiowania z paskiem „Rozpakowywanie” (`CopyDialog(extract=…)`), otwieranie/podgląd plików z archiwum
    (`materialize`), opcja `browse_archives`. Nowe okno postępu pakowania i rozpakowywania (`progresswin.py`):
    procenty z 7z `-bsp1`, zip `-dc`, tar `--checkpoint` przy pakowaniu i `pvcat.py` przy rozpakowywaniu.
    Poprawka: „..” zawsze na górze (`SortProxy.check_folder`).
22. **Dyski C64 i Amigi** (30.11.2026). `retro.py` w czystym Pythonie: CBM DOS (katalog 18/1, w D81 40/3; łańcuchy
    sektorów; nazwy PETSCII → tekst + rozszerzenie typu), AmigaDOS OFS/FFS (root = (bloki−1+zarezerwowane)/2,
    tablica haszująca + łańcuchy kolizji, listy bloków danych od końca tablicy + bloki rozszerzeń, OFS: 24 B
    nagłówka w bloku danych), RDB: RDSK → PART (DosEnvec od bajtu 128). Pola bloków liczone od końca bloku,
    więc działa też FFS z blokami 1–4 KB. PFS3/SFS: na razie tylko pusty folder z dopiskiem.
    Testowe obrazy robione `c1541` (VICE) i `xdftool`/`rdbtool` (amitools).
23. **Wersja 1.21** (30.11.2026, hotfixy po testach 1.2). Nazwy w widoku ikon zawsze widoczne (`RenameDelegate.sizeHint`
    = siatka, siatka na ikonę + 2 linie). Ctrl+kółko: jeden stopień na ząbek (suma `angleDelta` do 120 + 150 ms przerwy).
    Instalacja z dowolnego miejsca: `ravcommander/uruchom.sh` i `zainstaluj.sh` w folderze programu (przyczyna błędu:
    w `~/Programy` brakowało `run.sh`, na który wskazywał stary skrót). Podgląd DjVu (`DjvuPage`, `ddjvu` w QProcess,
    liczba stron z `djvused -e n`). PPM „Opróżnij kosz” na Koszu w lewym panelu (`ktrash6 --empty` → `gio trash --empty`
    → ręcznie `files/`, `info/`, `directorysizes`). Wersja i data w „O programie” z `__init__.py`. Dokumentacja
    otwierana przez `open_default` zamiast `QDesktopServices`.
24. **Wersja 1.3** (1.12.2026). PFS3 i SFS na dyskach Amigi (`retro._PfsFS`, `retro._SfsFS`, rozpoznawanie po DosType
    z RDB albo po pierwszych bajtach woluminu – `_open_volume`; `_rdb_partitions` zwraca też rozmiar sektora).
    Podgląd C64 pod F3 (`c64.py`, `preview.C64Page`: BASIC, SEQ, katalog dyskietki, przełącznik zestawu znaków).
    „Uruchom w emulatorze” (`emulators.py`, akcja `run_in_emulator` = Shift+F3, w PPM tylko dla plików C64/Amigi,
    zakładka Opcje → Emulatory, config `emulators`). Okruszki w pasku ścieżki i historia Alt+↓ (`pathbar.py`,
    config `breadcrumbs`, Widok → „Ścieżka jako okruszki”, Przejdź → „Historia folderów…”).
25. **Wersja 1.3, część 2** (1.12.2026, hotfixy i ulepszenia po testach McRava). Usuwanie wielu plików
    (`FilePanel.sel_rows`), miniatury jak w Dolphinie (warianty URI, xx-large, ffmpegthumbnailer, ponowienie po 30 s),
    DjVu: kółko przewija na następną stronę, `.ini/.cfg/.nfo/.log…` jako tekst (`preview.TEXT_EXT`, `.nfo/.diz` w CP437).
    Przycisk **Auto** przy odtwarzaczu (config `autoplay_audio`, `autoplay_video`). Okno „Plik już istnieje”:
    Zastąp/Pomiń/Zmień nazwy wszystkich, w CopyDialog lista „Gdy plik istnieje”. `fileops.ask()` z polem
    „Nie pytaj więcej” (config `confirm_copy`, `confirm_move`, nowe `confirm_trash`). Panel-podgląd bez zakładek
    i bez kopiowania do niego, tylko jeden podgląd naraz. Meta/Ctrl+Alt+klik = podgląd w drugim panelu
    (`FilePanel.preview_requested`). Zoom i przesuwanie w podglądzie (`preview.PanZoom`: obraz, PDF, DjVu).
    Płaska lista Ctrl+B (`flatview.py`). Kłódka szerokości lewego panelu (`favorites.lock_btn`, config
    `favorites_locked`). Amiberry domyślnym emulatorem Amigi (wybór w Opcjach, `emulators.amiga_emu`, WHDLoad `.lha`
    przez `--autoload`). Muzyka SID/MOD (`retroaudio.py`), IFF ILBM/ANIM i TGA (`retroimg.py`), obiekty 3D
    (`model3d.py`, `preview.Model3dPage`, config `viewer_3d`; McRav ma Exhibit z flatpaka).
26. **Poprawki po testach 1.3** (1.12.2026). Partycje HFS (Mac) na dyskach Amigi: `retro._HfsFS` (MDB „BD” na +1024,
    katalog i plik przepełnienia extentów jako drzewa B*, liście po `bthFNode`/`ndFLink`, rekordy 1 = folder, 2 = plik;
    gałąź zasobów jako „nazwa.rsrc”). Rozpoznawane w `_open_volume`, gdy wolumin nie zaczyna się od DOS/PFS/SFS –
    u McRava partycja „GaMeS” ma w RDB DosType DOS\1, a w środku HFS „Emplant” (emulator Maca). Obrazki: samo kółko
    powiększa, lewy przycisk przesuwa (`PanZoom(image=True)`). Podgląd z Win+klik jest chwilowy
    (`FilePanel.temp_preview`, sygnał `folder_clicked` → `MainWindow.end_temp_preview`); każde `set_view` go kasuje.
27. **Hotfix drag&drop** (1.12.2026). Upuszczanie na panel w widoku Ikony/Zwarty i przeciąganie z niego
    (błąd od 1.0, wyszedł przy testach McRava: kursor z blokadą) – `IconsView._dnd_on`. Pytanie po upuszczeniu
    otwiera się 250 ms po końcu przeciągania (Wayland). Obsługa `QEvent.Leave` przeniesiona z `TabScroll`
    do `FilePanel.eventFilter` (sypała AttributeError w konsoli).
28. **Wersja 1.4, etap 1** (2.12.2026). Podgląd hex pod F3 dla nieznanych plików i przycisk Hex/Edytuj hex
    (`hexview.py`, `PreviewPane._show_hex`), edytor hex (akcja `hex_editor`, Ctrl+Shift+F4: nadpisywanie, cofanie,
    szukanie tekst/hex, idź do adresu, kopia .bak). Wtyczki w Pythonie (`wtyczki.py`, przykłady w `wtyczki_przyklady/`,
    Narzędzia → Wtyczki, Ctrl+Alt+R). Porównanie katalogów w panelach z paskiem synchronizacji (`comparebar.py`, Shift+F2,
    config `compare_opts`; stare `tools.compare_dirs` zostało, ale nie jest używane). Kolejka kopiowania
    (`copyjob`, config `copy_queue`, Opcje → Operacje na plikach). Szukanie duplikatów (`dupes.py`, akcja
    `find_duplicates`, Ctrl+Shift+D). `actions._editor()` wspólne dla F4 i wtyczek. PKGBUILD: pkgver 1.4.
    Kopia przed zmianami: `~/Projekty/ravcommander-kopia-1.3.zip`.
29. **Po testach etapu 1** (2.12.2026, prośba McRava). Porównanie dwóch plików w hex obok siebie (`hexview.HexCompare`,
    Ctrl+Shift+F3): różnice na czerwono, F7/Shift+F7, lista różnic z wartościami, edycja obu plików, „Kopiuj bajty →”.
    Zastosowanie McRava: szukanie liczby żyć w zapisach gier (porównanie dwóch zapisów).
    `open_compare` pyta, gdy rozmiary różnią się o więcej niż config `hex_compare_limit_mb` (domyślnie 1, 0 = bez pytania,
    Opcje → Operacje na plikach) – prośba McRava.
30. **Wersja 1.4, etap 2 – retro** (2.12.2026). Zapis na .adf/.d64 i (po ostrzeżeniu) .hdf z RDB: F5/F6/przeciąganie,
    F8, F7 (`retrowrite.py`, `imagejob.py`), kopie w `~/.cache/rav-commander/kopie-obrazow`, config
    `confirm_image_write` (Opcje → Operacje na plikach), nowa dyskietka (akcja `new_disk`, Plik → Utwórz nowy,
    config `new_disk_last`). Ikony `.info` (miniatury + F3), 8SVX w podglądzie (`retroaudio.to_wav`).
    Nowe formaty jak foldery (`retro2.py`): .lha/.lzh (7z), .lzx, .dms, Atari .st/.msa, ZX .tap/.tzx, dyski HFS Maca;
    MacBinary z HFS (config `hfs_macbinary`, Opcje → Emulatory i 3D). Testowane na obrazach syntetycznych
    (xdftool fsck „clean”, rdbtool dla .hdf) – czekamy na testy McRava na prawdziwych dyskietkach.
31. **Wersja 1.4, etap 3** (2.12.2026). Zapis do ZIP/7z w panelu (`archwrite.py` przez `imagejob`: F5/F6, F8, F7;
    config `confirm_archive_write`). Serwery SFTP/FTP/WebDAV/SMB (`servers.py`, akcja `servers` Ctrl+Shift+N,
    menu Przejdź, sekcja „Moje serwery” w widoku Sieć; zapasowe sshfs dla SFTP). Pakiet AUR w `packaging/aur`;
    `packaging/arch/PKGBUILD` dostał pełniejsze optdepends (sshfs, gvfs, vice, fs-uae, sidplayfp…).
32. **Wersja 1.41 – hotfix po testach 1.4** (2.12.2026). Pakietu `xdms` nie ma w AUR (yay: „nie można znaleźć”) –
    `retro2.dms_to_adf` używa teraz `undms` (AUR: undms, `undms wej.dms wyj.adf`), a `xdms` tylko gdy już jest
    w systemie; poprawione README, PKGBUILD-y i podpowiedź `tool_hint`. Nowy `disc.py`: obrazy płyt CD/DVD jak foldery
    bez 7-Zip – .iso (2048 i surowe 2352), .bin/.cue (MODE1/MODE2 2352, 2336; ścieżka z .cue w stylu `C:\…` szukana
    obok .cue bez rozróżniania wielkości liter), .img/.mdf/.nrg/.toast/.cdr; Rock Ridge > Joliet > ISO (bez „;1”),
    pliki wieloczęściowe, CE/CL/RE z SUSP. Wpięty w `retro2.is_retro2/list_entries/extract` (przed 7z w archive.py),
    więc .iso z UDF bez ISO 9660 dalej idzie do 7z. Testowane na płytach McRava: scenapl-1995-exe.iso (4140 pozycji),
    Amiga Tools 4.iso (30042), CDPD_IV.bin/.cue (MODE1/2352, 50816) – spis < 1 s, wypakowane pliki poprawne (.info E310,
    pliki wykonywalne Amigi) – oraz na syntetycznych ISO z Rock Ridge i Joliet (pycdlib). Trzy propozycje własnej ikony
    w `ikony-propozycje/` (abstrakcyjna, dwa panele, dyskietka) – do wyboru przez McRava przed publikacją 1.5.
    Kopia przed zmianami: `~/Projekty/ravcommander-kopia-1.4.zip`.
33. **Ikona publiczna** (2.12.2026, wybór McRava: propozycja 3 – dyskietka z dwoma panelami na etykiecie).
    `assets/ravcommander.svg` i `.png` (256 px); `mainwindow.ICON` bierze peponerd2.webp, gdy plik jest (lokalnie u McRava),
    inaczej ravcommander.png. PKGBUILD-y i onefile instalują ravcommander.png/svg, `install-desktop.sh` woli Pepe, gdy jest.
    McRav może później podmienić ikonę na własną (wystarczy zastąpić oba pliki w assets/).
34. **Wersja 1.5** (2.12.2026). Etap 1 (hex): zakładki w edytorze hex (`hexmarks.py`, karta „Zakładki”, Ctrl+D,
    zmiana wartości dwuklikiem, kopiowanie zakładek z innego pliku), disassembler 6502/68000 (`disasm.py`,
    `disasmview.py`; karta w edytorze, przycisk Disasm w podglądzie F3; PRG z SYS, hunki Amigi, skoki dwuklikiem),
    szukacz wartości w zapisach gier (`cheatfinder.py`, akcja `cheat_finder` Ctrl+Shift+W; 8/16/32 bit LE/BE, BCD,
    „o 1 mniej”, zawężanie, zakładka i zapis wartości z .bak). Etap 2: sektory dyskietek (`sectors.py`, akcja
    `disk_sectors` Ctrl+Shift+B, też w PPM dla .d64/.d71/.d81/.adf), porównanie plików tekstowych (`textdiff.py`,
    akcja `text_compare` Ctrl+Shift+K; wspólne `actions._two_files` z porównaniem hex), wtyczki z własnym podglądem
    (`@podglad`, klasa `Podglad`, `preview.PluginPage`, przykłady 6 – CSV i 7 – Koala Painter). PKGBUILD-y: pkgver 1.5.
    Kopia przed zmianami: `~/Projekty/ravcommander-kopia-1.41.zip`.
