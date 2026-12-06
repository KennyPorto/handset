#!/bin/sh
# Build build/Handset-<version>-x86_64.AppImage.
#
#   sh scripts/build-appimage.sh            build in a Fedora 42 container (podman or docker)
#   sh scripts/build-appimage.sh --native   build with this system's own packages
#
# The container works from any distro and gives the widest reach: the AppImage needs glibc
# 2.41 or newer, which every distro with PipeWire 1.4+ has. A native build needs at least
# the glibc of the system it was built on, and PySide6, Kirigami, KDE's desktop style,
# qmlimportscanner, the Breeze icons and patchelf installed (it says which are missing).
#
# The host provides PipeWire, BlueZ, pactl, D-Bus, graphics drivers and fonts; Python, Qt and
# Kirigami come in the AppImage.
set -eu
cd "$(dirname "$0")/.."

if [ "${1:-}" = "--native" ]; then
    export HANDSET_APPIMAGE_BUILD=native
elif [ -z "${HANDSET_APPIMAGE_BUILD:-}" ]; then
    engine=$(command -v podman || command -v docker) || {
        echo "build-appimage: needs podman or docker, or run it with --native" >&2
        exit 1
    }
    exec "$engine" run --rm -e HANDSET_APPIMAGE_BUILD=container -v "$PWD:/src:Z" -w /src \
        registry.fedoraproject.org/fedora:42 sh scripts/build-appimage.sh
fi

if [ "$HANDSET_APPIMAGE_BUILD" = container ]; then
    dnf -y -q install python3 python3-pyside6 python3-jeepney kf6-kirigami kf6-qqc2-desktop-style \
        breeze-icon-theme qt6-qtwayland qt6-qtsvg qt6-qtdeclarative-devel patchelf file curl
fi

version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
python3 scripts/build-appimage.py build/AppDir

tool=build/appimagetool-x86_64.AppImage
if [ ! -x "$tool" ]; then
    curl -fsSL -o "$tool" \
        https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage
    chmod +x "$tool"
fi
# No FUSE in a container: let appimagetool unpack itself instead of mounting.
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 "$tool" --no-appstream build/AppDir \
    "build/Handset-${version}-x86_64.AppImage"
