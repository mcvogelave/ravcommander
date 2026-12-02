#!/usr/bin/env bash
# Uruchamia Rav Commandera (właściwy skrypt jest w folderze programu: ravcommander/uruchom.sh).
exec bash "$(dirname "$(readlink -f "$0")")/ravcommander/uruchom.sh" "$@"
