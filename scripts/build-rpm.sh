#!/bin/sh
# Build build/rpm/handset-<version>-1.noarch.rpm for Fedora 42+ (and derivatives such as
# Nobara and Bazzite's base). Needs rpmbuild: `sudo dnf install rpm-build`, or run it in
# a Fedora container on other distros.
#
# Handset goes in /usr/share/handset, not Python's site-packages, whose path changes with
# the Python version: this way one noarch package works on every Fedora release.
set -eu
cd "$(dirname "$0")/.."
version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
top=$PWD/build/rpm
rm -rf "$top"
mkdir -p "$top/SOURCES" "$top/SPECS"

# The source tarball, from the working tree so uncommitted changes are included.
tar --exclude=__pycache__ --transform "s,^,handset-$version/," \
    -czf "$top/SOURCES/handset-$version.tar.gz" handset data LICENSE README.md

cat > "$top/SPECS/handset.spec" <<EOF
Name:           handset
Version:        $version
Release:        1%{?dist}
Summary:        Answer your phone calls on your PC over Bluetooth
License:        MIT
URL:            https://github.com/KennyPorto/handset
Source0:        handset-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3 >= 3.11
Requires:       python3-pyside6 >= 6.8
Requires:       python3-jeepney
Requires:       kf6-kirigami
Requires:       kf6-qqc2-desktop-style
Requires:       pipewire >= 1.4
Requires:       pipewire-libs
Requires:       wireplumber
Requires:       bluez
# pactl, to move call audio to the speaker and microphone chosen in Settings
Requires:       pulseaudio-utils
Requires:       hicolor-icon-theme
# Contacts from the phone (optional)
Recommends:     bluez-obexd

%description
Handset makes your PC a Bluetooth hands-free device for your phone, like a
car kit: answer, decline and place calls through your PC's headset and mic.
Works with Android and iPhone, with nothing to install on the phone.
Needs PipeWire 1.4 or newer.

%prep
%autosetup

%build

%install
install -d %{buildroot}%{_datadir}/handset/handset/qml
install -pm644 handset/*.py %{buildroot}%{_datadir}/handset/handset/
install -pm644 handset/qml/*.qml %{buildroot}%{_datadir}/handset/handset/qml/
install -d %{buildroot}%{_bindir}
cat > %{buildroot}%{_bindir}/handset <<'LAUNCHER'
#!/usr/bin/python3 -s
import sys
sys.path.insert(0, "%{_datadir}/handset")
from handset.app import main
sys.exit(main())
LAUNCHER
chmod 755 %{buildroot}%{_bindir}/handset
install -Dpm644 data/io.github.kennyporto.Handset.desktop -t %{buildroot}%{_datadir}/applications
install -Dpm644 data/io.github.kennyporto.Handset.metainfo.xml -t %{buildroot}%{_metainfodir}
install -Dpm644 data/io.github.kennyporto.Handset.svg \
    -t %{buildroot}%{_datadir}/icons/hicolor/scalable/apps

%files
%license LICENSE
%doc README.md
%{_bindir}/handset
%{_datadir}/handset/
%{_datadir}/applications/io.github.kennyporto.Handset.desktop
%{_metainfodir}/io.github.kennyporto.Handset.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/io.github.kennyporto.Handset.svg

%changelog
* $(LC_ALL=C date -u '+%a %b %d %Y') KennyPorto <kennyporto@users.noreply.github.com> - $version-1
- Built from source; see CHANGELOG.md
EOF

rpmbuild -bb --define "_topdir $top" "$top/SPECS/handset.spec"
find "$top/RPMS" -name '*.rpm' -exec mv {} "$top/" \;
ls "$top"/*.rpm
