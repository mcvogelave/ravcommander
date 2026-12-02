#!/usr/bin/env bash
# Dodaje Rav Commandera do menu programów KDE i na pulpit (ikona peponerd2).
# Działa z miejsca, w którym leży folder z programem: przeniesiesz folder – uruchom ten skrypt
# jeszcze raz, a skrót w menu i na pulpicie wskaże nowe miejsce.
set -e
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
chmod +x "$DIR/uruchom.sh" "$DIR/zainstaluj.sh" 2>/dev/null || true   # po rozpakowaniu z ZIP-a bity +x giną

# Exec w pliku .desktop: ścieżka w cudzysłowie, ze znakami specjalnymi poprzedzonymi „\”
q() { local s="$1"; s="${s//\\/\\\\\\\\}"; s="${s//\"/\\\\\"}"; s="${s//\`/\\\\\`}"; s="${s//\$/\\\\\$}"; printf '"%s"' "$s"; }

ENTRY="[Desktop Entry]
Type=Application
Name=Rav Commander
GenericName=Menedżer plików
Comment=Dwuokienkowy menedżer plików
Exec=bash $(q "$DIR/uruchom.sh")
Icon=$DIR/assets/peponerd2.png
Terminal=false
Categories=Utility;System;FileManager;
StartupWMClass=ravcommander"

APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Pulpit")"
mkdir -p "$APPS"
printf '%s\n' "$ENTRY" > "$APPS/ravcommander.desktop"
echo "Menu programów: $APPS/ravcommander.desktop"
printf '%s\n' "$ENTRY" > "$DIR/Rav Commander.desktop"
chmod +x "$DIR/Rav Commander.desktop"
echo "Skrót w folderze programu: $DIR/Rav Commander.desktop"
if [ -d "$DESK" ]; then
  printf '%s\n' "$ENTRY" > "$DESK/ravcommander.desktop"
  chmod +x "$DESK/ravcommander.desktop"
  echo "Pulpit: $DESK/ravcommander.desktop"
fi
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
# KDE od razu odświeża menu (bez wylogowania)
for k in kbuildsycoca6 kbuildsycoca5; do
  command -v "$k" >/dev/null && { "$k" >/dev/null 2>&1 || true; break; }
done
echo "Gotowe. Rav Commander jest w menu (Narzędzia) i na pulpicie."
echo "Program: $DIR"
