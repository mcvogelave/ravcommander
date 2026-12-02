#!/usr/bin/env bash
# Dodaje Rav Commandera do menu programów KDE i na pulpit (ikona: peponerd2, jeśli jest, inaczej dyskietka ravcommander.png).
set -e
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
ICON="$DIR/ravcommander/assets/peponerd2.png"
[ -f "$ICON" ] || ICON="$DIR/ravcommander/assets/ravcommander.png"
ENTRY="[Desktop Entry]
Type=Application
Name=Rav Commander
GenericName=Menedżer plików
Comment=Dwuokienkowy menedżer plików
Exec=bash $DIR/run.sh
Path=$DIR
Icon=$ICON
Terminal=false
Categories=Utility;System;FileManager;
StartupWMClass=ravcommander"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Pulpit")"
mkdir -p "$APPS"
printf '%s\n' "$ENTRY" > "$APPS/ravcommander.desktop"
echo "Menu programów: $APPS/ravcommander.desktop"
if [ -d "$DESK" ]; then
  printf '%s\n' "$ENTRY" > "$DESK/ravcommander.desktop"
  chmod +x "$DESK/ravcommander.desktop"
  echo "Pulpit: $DESK/ravcommander.desktop"
fi
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
echo "Gotowe. Rav Commander jest w menu (Narzędzia) i na pulpicie."
