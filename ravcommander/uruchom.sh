#!/usr/bin/env bash
# Uruchamia Rav Commandera z katalogu, w którym leży ten skrypt (folder z programem).
# Folder można przenieść gdziekolwiek i nazwać dowolnie – skrypt sam go odnajduje.
# Na Garudzie/Arch najlepiej: sudo pacman -S pyside6  (Qt z systemu = wygląd i ikony KDE).
# Jeśli systemowego PySide6 brak, tworzy środowisko w ~/.local/share/rav-commander/venv.
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PY=python3
if ! python3 -c "import PySide6" 2>/dev/null; then
  VENV="${XDG_DATA_HOME:-$HOME/.local/share}/rav-commander/venv"
  if [ ! -x "$VENV/bin/python" ]; then
    echo "Brak systemowego PySide6 (sudo pacman -S pyside6). Instaluję do $VENV…"
    python3 -m venv "$VENV" && "$VENV/bin/pip" install -q PySide6 || exit 1
  fi
  PY="$VENV/bin/python"
fi
# Ładujemy pakiet pod nazwą „ravcommander” niezależnie od nazwy folderu.
exec "$PY" -c '
import importlib.util, sys
d = sys.argv[1]
spec = importlib.util.spec_from_file_location("ravcommander", d + "/__init__.py", submodule_search_locations=[d])
mod = importlib.util.module_from_spec(spec)
sys.modules["ravcommander"] = mod
spec.loader.exec_module(mod)
sys.argv = [d] + sys.argv[2:]
from ravcommander.__main__ import main
main()
' "$DIR" "$@"
