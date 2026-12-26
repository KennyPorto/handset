#!/bin/sh
# Packs the Python parts of a Handset Flatpak build into the archive FlatPark installs
# (attach it to each GitHub release under this exact name). FlatPark runs it on the
# same org.kde.Platform runtime with: PYTHONPATH=<archive>/site-packages python3 -m handset
# Usage: scripts/flatpark-tarball.sh [path to the build's files/ dir, default: installed app]
set -eu
files="${1:-$(flatpak info -l io.github.kennyporto.Handset//master)/files}"
sp="$(echo "$files"/lib/python3.*/site-packages)"
out="$PWD/handset-linux-x86_64-flatpark.tar.gz"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
dst="$tmp/site-packages"; mkdir -p "$dst"

cp -r "$sp/handset" "$sp/jeepney" "$dst/"
# PySide6 is not packed: org.kde.Platform has it since 6.12.
find "$dst" -name __pycache__ -prune -exec rm -rf {} +
tar --owner=0 --group=0 -czf "$out" -C "$tmp" site-packages
ls -lh "$out"
