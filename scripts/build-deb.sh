#!/bin/sh
# Build build/handset_<version>-1_all.deb for Debian 13+ and Ubuntu 25.10+.
# Needs dpkg-deb (run it in a Debian/Ubuntu container on other distros).
set -eu
cd "$(dirname "$0")/.."
version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
root=build/deb
rm -rf "$root"

py=$root/usr/lib/python3/dist-packages/handset
mkdir -p "$py/qml" "$root/usr/bin" "$root/DEBIAN"
cp handset/*.py "$py/"
cp handset/qml/*.qml "$py/qml/"
printf '#!/usr/bin/python3\nimport sys\nfrom handset.app import main\nsys.exit(main())\n' > "$root/usr/bin/handset"
chmod 755 "$root/usr/bin/handset"
install -Dm644 data/io.github.kennyporto.Handset.desktop -t "$root/usr/share/applications"
install -Dm644 data/io.github.kennyporto.Handset.metainfo.xml -t "$root/usr/share/metainfo"
install -Dm644 data/io.github.kennyporto.Handset.svg -t "$root/usr/share/icons/hicolor/scalable/apps"
install -Dm644 LICENSE "$root/usr/share/doc/handset/copyright"

cat > "$root/DEBIAN/control" <<EOF
Package: handset
Version: $version-1
Architecture: all
Maintainer: KennyPorto <kennyporto@users.noreply.github.com>
Homepage: https://github.com/KennyPorto/handset
Section: comm
Priority: optional
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: python3, python3-jeepney,
 python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtwidgets,
 python3-pyside6.qtnetwork, python3-pyside6.qtqml, python3-pyside6.qtquick,
 python3-pyside6.qtquickcontrols2,
 qml6-module-qtcore, qml6-module-qtquick, qml6-module-qtquick-controls,
 qml6-module-qtquick-layouts, qml6-module-org-kde-kirigami, qml6-module-org-kde-desktop,
 pipewire (>= 1.4), wireplumber, libspa-0.2-bluetooth, bluez
Recommends: bluez-obexd
Description: Answer your phone calls on your PC over Bluetooth
 Handset makes your PC a Bluetooth hands-free device for your phone, like a
 car kit: answer, decline and place calls through your PC's headset and mic.
 Works with Android and iPhone, with nothing to install on the phone.
 Needs PipeWire 1.4 or newer.
EOF

find "$root" -name __pycache__ -prune -exec rm -rf {} +
dpkg-deb --root-owner-group --build "$root" "build/handset_${version}-1_all.deb"
