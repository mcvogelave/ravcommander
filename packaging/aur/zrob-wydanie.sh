#!/usr/bin/env bash
# Robi paczkę źródeł ravcommander-<wersja>.tar.gz (to samo, co GitHub daje dla tagu v<wersja>)
# i sprawdza PKGBUILD lokalnie, bez internetu. Użycie: bash zrob-wydanie.sh
set -e
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
VER="$(sed -n 's/^__version__ *= *"\(.*\)"/\1/p' "$ROOT/ravcommander/__init__.py")"
[ -n "$VER" ] || VER="$(sed -n 's/^pkgver=//p' "$HERE/PKGBUILD")"
OUT="$HERE/ravcommander-$VER.tar.gz"
tar --exclude='__pycache__' --exclude='*.pyc' --exclude='packaging/aur/*.tar.gz' \
    --exclude='packaging/aur/pkg' --exclude='packaging/aur/src' \
    --transform "s,^\.,ravcommander-$VER," -C "$ROOT" -czf "$OUT" .
echo "Paczka źródeł: $OUT"
sha256sum "$OUT"
if [ "$1" = "--test" ]; then
  # lokalna próba makepkg: PKGBUILD z plikiem zamiast adresu w sieci
  T="$(mktemp -d)"
  cp "$OUT" "$T/"
  sed "s|^source=.*|source=(\"ravcommander-$VER.tar.gz\")|" "$HERE/PKGBUILD" > "$T/PKGBUILD"
  (cd "$T" && makepkg -f --noconfirm && namcap ./*.pkg.tar.* 2>/dev/null || true)
  echo "Pakiet testowy w: $T"
fi
