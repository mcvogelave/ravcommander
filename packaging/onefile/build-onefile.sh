#!/usr/bin/env bash
# Rav Commander jako JEDEN plik wykonywalny (Nuitka) – na inny komputer z Linuksem, bez Pythona.
# Uwaga: plik ma ok. 150–250 MB i zawiera własne Qt, więc wygląd może się różnić od KDE
# (na Garudzie lepiej używać pakietu z packaging/arch). Pierwsza kompilacja trwa kilka–kilkanaście minut.
#
# Wymagania (raz):  sudo pacman -S python-pip gcc patchelf ccache
#                   python3 -m venv ~/.venv-nuitka && ~/.venv-nuitka/bin/pip install nuitka pyside6 zstandard
# Użycie:           ./build-onefile.sh      → wynik: dist/RavCommander
set -e
cd "$(dirname "$(readlink -f "$0")")"
ROOT="$(cd ../.. && pwd)"
PY="${PYTHON:-$HOME/.venv-nuitka/bin/python}"
[ -x "$PY" ] || PY=python3
mkdir -p dist
"$PY" -m nuitka \
  --onefile \
  --enable-plugin=pyside6 \
  --include-package=ravcommander \
  --include-data-dir="$ROOT/ravcommander/assets=ravcommander/assets" \
  --include-data-files="$ROOT/Rav-Commander-dokumentacja.pdf=Rav-Commander-dokumentacja.pdf" \
  --linux-icon="$ROOT/ravcommander/assets/ravcommander.png" \
  --output-dir=dist \
  --output-filename=RavCommander \
  --remove-output \
  --assume-yes-for-downloads \
  "$ROOT/packaging/onefile/start.py"
echo "Gotowe: $(pwd)/dist/RavCommander"
