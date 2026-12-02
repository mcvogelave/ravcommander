# Rav Commander w AUR – instrukcja

AUR (Arch User Repository) to zbiór przepisów na pakiety. W AUR nie leży sam program, tylko plik
`PKGBUILD`, który mówi, skąd pobrać źródła i jak je zainstalować. Dlatego kod Rav Commandera musi być
**publicznie dostępny w internecie** (np. GitHub, Codeberg) – inaczej AUR go nie przyjmie.

Do własnego użytku AUR nie jest potrzebny: `../arch/PKGBUILD` buduje pakiet prosto z folderu projektu
(`cd packaging/arch && makepkg -si`).

## Co jest w tym folderze

| Plik | Do czego |
|---|---|
| `PKGBUILD` | Przepis dla AUR: pobiera wydanie `v1.5` z publicznego repozytorium |
| `.SRCINFO` | Opis pakietu dla strony AUR (po każdej zmianie PKGBUILD: `makepkg --printsrcinfo > .SRCINFO`) |
| `zrob-wydanie.sh` | Robi `ravcommander-1.5.tar.gz` ze źródłami; z `--test` buduje pakiet lokalnie (próba bez internetu) |

## Kroki (jednorazowo)

1. **Licencja** – plik `LICENSE` (GPL-3.0) jest już w katalogu projektu i wpisany w PKGBUILD.
2. **Publiczne repozytorium** `github.com/mcvogelave/ravcommander` z tagiem wersji (np. `v1.5`).
   Adres i podpis (`mcvogelave`, e-mail noreply z GitHuba) są już w PKGBUILD – przy innej wersji zmień `pkgver`.
3. **Konto w AUR**: https://aur.archlinux.org/register – w profilu wklej publiczny klucz SSH
   (`ssh-keygen -t ed25519`, potem zawartość `~/.ssh/id_ed25519.pub`).
4. Sprawdzenie i wysłanie:

```fish
cd ~/Projekty/ravcommander/packaging/aur
bash zrob-wydanie.sh --test          # próba budowania (makepkg + namcap)
updpkgsums                           # prawdziwa suma sha256 pobranego wydania
makepkg --printsrcinfo > .SRCINFO
git clone ssh://aur@aur.archlinux.org/ravcommander.git ~/aur-ravcommander
cp PKGBUILD .SRCINFO ~/aur-ravcommander/
cd ~/aur-ravcommander; git add PKGBUILD .SRCINFO; git commit -m "Rav Commander 1.5"; git push
```

Potem każdy (też Ty na innym komputerze) instaluje: `yay -S ravcommander`.

## Nowa wersja

Nowy tag w repozytorium (np. `v1.6`), w PKGBUILD `pkgver=1.6` i `pkgrel=1`, potem `updpkgsums`,
`makepkg --printsrcinfo > .SRCINFO`, commit i push do AUR. Poprawka samego PKGBUILD bez zmiany programu:
tylko `pkgrel=2`.
