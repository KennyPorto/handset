#!/usr/bin/env python3
"""Assemble the AppDir for the AppImage. Run by build-appimage.sh.

Copies Python, PySide6, jeepney, Handset, the Qt plugins and QML modules it loads (Kirigami
and KDE's desktop style included), the Breeze icons, and every shared library those need
except the ones that must come from the host (see HOST_LIBS). Each bundled library then
gets an RPATH to the bundle's library folder, so nothing depends on LD_LIBRARY_PATH: that
would leak into pactl, which Handset runs from the host.

Nothing here assumes a distro's layout: Python says where its packages and standard library
are, and the Qt that PySide6 loads says where its plugins and QML modules are. So this works
with Fedora's, Debian's or Arch's packages, or with PySide6 from pip, as long as Kirigami
was built for the same Qt.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

APP_ID = "io.github.kennyporto.Handset"
SRC = Path(__file__).resolve().parent.parent
PYVER = f"python{sys.version_info.major}.{sys.version_info.minor}"
PYSIDE_MODULES = {"QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtQml", "QtQuick",
                  "QtQuickControls2", "QtOpenGL"}
QT_PLUGINS = ["platforms", "wayland-decoration-client", "wayland-graphics-integration-client",
              "wayland-shell-integration", "xcbglintegrations", "imageformats/libqsvg.so",
              "iconengines", "platforminputcontexts", "kf6/kirigami",
              "platformthemes/libqxdgdesktopportal.so"]

# Where things go inside the AppDir. Python's own folder name depends on how it was built
# (lib64 on Fedora, lib on Debian and Arch): it looks for its standard library there.
LIB = Path("usr/lib")                       # bundled shared libraries
STDLIB = Path("usr") / sys.platlibdir / PYVER
PACKAGES = Path("usr/lib/handset/python")   # PySide6, jeepney, Handset: added to sys.path
QT_DIR = Path("usr/lib/qt6")

# The host's own copies of these must be used: the C library and its parts, graphics
# drivers and what they load, and the display, font and audio stacks that talk to services
# running on the host. Based on AppImage's excludelist.
HOST_LIBS = re.compile(r"^(" + "|".join([
    r"ld-linux.*", r"libc", r"libm", r"libdl", r"libpthread", r"librt", r"libresolv",
    r"libutil", r"libnsl", r"libanl", r"libBrokenLocale", r"libmvec", r"libthread_db",
    r"libgcc_s", r"libstdc\+\+",
    r"libGL", r"libGLX", r"libGLdispatch", r"libOpenGL", r"libEGL", r"libGLESv2", r"libgbm",
    r"libdrm.*", r"libvulkan",
    # X11: only the core and what graphics drivers use. Qt's helpers (libxcb-cursor, -icccm,
    # -keysyms…, libxkbcommon-x11, libSM) are missing on many desktops, so they're bundled.
    r"libX11", r"libX11-xcb", r"libxcb", r"libxcb-(dri2|dri3|glx|present|sync|xfixes|randr|shm)",
    r"libXau", r"libXdmcp", r"libXext", r"libXrender", r"libXi", r"libXfixes", r"libXcursor",
    r"libXrandr", r"libxshmfence",
    r"libwayland-client", r"libwayland-cursor", r"libwayland-egl", r"libwayland-server",
    r"libxkbcommon",
    r"libfontconfig", r"libfreetype", r"libharfbuzz", r"libexpat", r"libz",
    r"libdbus-1", r"libasound", r"libpulse.*", r"libpipewire.*", r"libsystemd", r"libudev",
    r"libuuid",
]) + r")\.so(\.\d+)*$")

MISSING_HELP = """\
build-appimage: {what} not found. Install it, or build in the container (the default).
  Fedora:        sudo dnf install {fedora}
  Debian/Ubuntu: sudo apt install {debian}
  Arch:          sudo pacman -S {arch}"""


def missing(what, fedora, debian, arch):
    sys.exit(MISSING_HELP.format(what=what, fedora=fedora, debian=debian, arch=arch))


def copy(src, dst, ignore=None):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, symlinks=True, ignore=ignore, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst, follow_symlinks=True)


def is_elf(path):
    if path.is_symlink() or not path.is_file():
        return False
    with open(path, "rb") as f:
        return f.read(4) == b"\x7fELF"


def needed(elf):
    """The shared libraries an ELF file loads, resolved against the build system."""
    out = subprocess.run(["ldd", str(elf)], capture_output=True, text=True).stdout
    return [Path(m.group(2)) for m in re.finditer(r"^\s*(\S+) => (/\S+)", out, re.M)]


def package(name):
    """Where a package is installed, wherever the distro (or pip) put it: Fedora uses
    /usr/lib even for compiled ones, Debian dist-packages, and sysconfig may say /usr/local."""
    spec = importlib.util.find_spec(name)
    if spec is None or not spec.origin:
        return None
    return Path(spec.origin).parent


def search_paths(env, builtin):
    """Qt's own folder first, then any extra ones the environment adds."""
    extra = [Path(p) for p in os.environ.get(env, "").split(":") if p]
    return [p for p in [Path(builtin), *extra] if p.is_dir()]


class Qt:
    """The Qt that PySide6 loads, and where it keeps things."""

    def __init__(self):
        if not package("PySide6"):
            missing("PySide6", "python3-pyside6", "python3-pyside6.qtquick", "pyside6")
        from PySide6.QtCore import QLibraryInfo, qVersion
        path = QLibraryInfo.path
        where = QLibraryInfo.LibraryPath
        self.version = qVersion()
        self.plugins = search_paths("QT_PLUGIN_PATH", path(where.PluginsPath))
        self.qml = search_paths("QML_IMPORT_PATH", path(where.QmlImportsPath))
        self.tools = [Path(path(where.LibraryExecutablesPath)), Path(path(where.BinariesPath))]

    def find_qml(self, module):
        return next((root / module for root in self.qml
                     if (root / module / "qmldir").exists()), None)

    def find_plugin(self, name):
        return next((root / name for root in self.plugins if (root / name).exists()), None)

    def scanner(self):
        for folder in self.tools:
            if (folder / "qmlimportscanner").exists():
                return str(folder / "qmlimportscanner")
        found = shutil.which("qmlimportscanner6") or shutil.which("qmlimportscanner")
        if not found:
            missing("qmlimportscanner", "qt6-qtdeclarative-devel", "qt6-declarative-dev-tools",
                    "qt6-declarative")
        return found


def python(appdir):
    usr = appdir / "usr"
    copy(Path(os.path.realpath(sys.executable)), usr / "bin/python3")
    skip = shutil.ignore_patterns("site-packages", "dist-packages", "test", "tests", "idlelib",
                                  "tkinter", "turtledemo", "ensurepip", "_tkinter*",
                                  "*.opt-1.pyc", "*.opt-2.pyc")
    # Where the standard library really is, from where Python loaded it: Fedora patches
    # sysconfig to point some of its paths at /usr/local, for pip.
    copy(Path(os.__file__).parent, appdir / STDLIB, ignore=skip)
    dynload = next((Path(p) for p in sys.path if p.endswith("lib-dynload")), None)
    if dynload and not (appdir / STDLIB / "lib-dynload").exists():
        copy(dynload, appdir / STDLIB / "lib-dynload", ignore=skip)

    def pyside_ignore(directory, names):
        """Only the modules Handset uses: the folder also holds Qt's developer tools, and
        with pip, Qt itself (its libraries are picked up below, as dependencies)."""
        if Path(directory).name != "PySide6":
            return set()
        keep = {"__init__.py", "_config.py", "_git_pyside_version.py", "__pycache__", "support"}
        return {n for n in names if n not in keep and n.split(".")[0] not in PYSIDE_MODULES}

    for name, ignore, hint in (
            ("PySide6", pyside_ignore, ("python3-pyside6", "python3-pyside6.qtquick", "pyside6")),
            ("shiboken6", None, ("python3-shiboken6", "python3-shiboken6", "shiboken6")),
            ("jeepney", shutil.ignore_patterns("tests"), ("python3-jeepney", "python3-jeepney",
                                                          "python-jeepney"))):
        found = package(name)
        if not found:
            missing(name, *hint)
        copy(found, appdir / PACKAGES / name, ignore=ignore)
    copy(SRC / "handset", appdir / PACKAGES / "handset",
         ignore=shutil.ignore_patterns("__pycache__"))


def qml_modules(qt):
    """The QML module folders Handset imports, directly or through other modules."""
    for module, hint in (("org/kde/kirigami", ("kf6-kirigami", "qml6-module-org-kde-kirigami",
                                               "kirigami")),
                         ("org/kde/desktop", ("kf6-qqc2-desktop-style",
                                              "qml6-module-org-kde-desktop",
                                              "qqc2-desktop-style"))):
        if not qt.find_qml(module):
            where = ", ".join(map(str, qt.qml))
            missing(f"{module.replace('/', '.')} (for Qt {qt.version}, in {where})", *hint)
    with tempfile.TemporaryDirectory() as tmp:
        # Loaded at run time rather than imported: KDE's desktop style for the controls.
        Path(tmp, "Style.qml").write_text(
            "import org.kde.desktop\nimport org.kde.kirigami\nItem {}\n")
        args = [qt.scanner(), "-rootPath", str(SRC / "handset/qml"), "-rootPath", tmp]
        for root in qt.qml:
            args += ["-importPath", str(root)]
        out = subprocess.run(args, capture_output=True, text=True, check=True).stdout
    modules = {}
    for entry in json.loads(out):
        if entry.get("type") == "module" and entry.get("path"):
            path = Path(entry["path"])
            root = next((r for r in qt.qml if path.is_relative_to(r)), None)
            if root:
                modules[path] = path.relative_to(root)
    return modules


def bundle_qt(appdir, qt):
    for name in QT_PLUGINS:
        found = qt.find_plugin(name)
        if found:
            copy(found, appdir / QT_DIR / "plugins" / name)
        elif name == "kf6/kirigami":
            missing("Kirigami's platform plugin", "kf6-qqc2-desktop-style",
                    "qml6-module-org-kde-desktop", "qqc2-desktop-style")

    modules = qml_modules(qt)
    for module, rel in modules.items():
        dest = appdir / QT_DIR / "qml" / rel
        if rel.parts[:2] in (("org", "kde"), ("QtQuick", "Controls")):
            copy(module, dest)  # whole: styles and platform parts load at run time
            continue
        # Only this module's own files: subfolders with a qmldir are other modules.
        for item in module.iterdir():
            if item.is_dir() and any(item.rglob("qmldir")) and item not in modules:
                continue
            copy(item, dest / item.name)

    # Python is the application binary, so Qt looks for qt.conf next to it.
    (appdir / "usr/bin/qt.conf").write_text(
        f"[Paths]\nPrefix = ..\nPlugins = {QT_DIR.relative_to('usr')}/plugins\n"
        f"QmlImports = {QT_DIR.relative_to('usr')}/qml\n")


def data(appdir):
    share = appdir / "usr/share"
    xdg = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    data_dirs = [Path(d) for d in xdg.split(":") if d]
    for theme in ("breeze", "breeze-dark"):
        found = next((d / "icons" / theme for d in data_dirs
                      if (d / "icons" / theme / "index.theme").exists()), None)
        if not found:
            missing(f"The {theme} icon theme",
                    "breeze-icon-theme", "breeze-icon-theme", "breeze-icons")
        copy(found, share / "icons" / theme)
    copy(SRC / f"data/{APP_ID}.svg", share / f"icons/hicolor/scalable/apps/{APP_ID}.svg")
    copy(SRC / f"data/{APP_ID}.metainfo.xml", share / f"metainfo/{APP_ID}.appdata.xml")
    copy(SRC / f"data/{APP_ID}.desktop", appdir / f"{APP_ID}.desktop")
    copy(SRC / f"data/{APP_ID}.svg", appdir / f"{APP_ID}.svg")
    (appdir / ".DirIcon").symlink_to(f"{APP_ID}.svg")

    (appdir / "usr/bin/handset").write_text(
        "import sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / '{PACKAGES}'))\n"
        "from PySide6.QtGui import QIcon\n"
        "# Outside KDE the system theme lacks Handset's icons.\n"
        "QIcon.setFallbackThemeName('breeze')\n"
        "from handset.app import main\n"
        "sys.exit(main())\n")
    apprun = appdir / "AppRun"
    apprun.write_text(
        '#!/bin/sh\n'
        'here="$(dirname "$(readlink -f "$0")")"\n'
        'export PYTHONHOME="$here/usr" PYTHONNOUSERSITE=1\n'
        'unset PYTHONPATH PYTHONSTARTUP\n'
        '# The bundled Breeze icons, behind the desktop\'s own data folders.\n'
        'export XDG_DATA_DIRS="${XDG_DATA_DIRS:-/usr/local/share:/usr/share}:$here/usr/share"\n'
        'exec "$here/usr/bin/python3" -s "$here/usr/bin/handset" "$@"\n')
    apprun.chmod(0o755)


def libraries(appdir):
    """Bundle every library the ELF files need, then point them all at the bundle's."""
    if not shutil.which("patchelf"):
        missing("patchelf", "patchelf", "patchelf", "patchelf")
    lib = appdir / LIB
    seen = set()
    queue = [p for p in appdir.rglob("*") if is_elf(p)]
    while queue:
        for dep in needed(queue.pop()):
            if dep.name in seen or HOST_LIBS.match(dep.name):
                continue
            seen.add(dep.name)
            copy(dep, lib / dep.name)
            queue.append(lib / dep.name)

    for elf in (p for p in appdir.rglob("*") if is_elf(p)):
        rel = os.path.relpath(lib, elf.parent)
        rpath = "$ORIGIN" if rel == "." else f"$ORIGIN/{rel}"
        subprocess.run(["patchelf", "--force-rpath", "--set-rpath", rpath, str(elf)], check=True)
    return seen


def main():
    if not os.environ.get("HANDSET_APPIMAGE_BUILD") or len(sys.argv) != 2:
        sys.exit("This is a helper. Build the AppImage with: sh scripts/build-appimage.sh")
    appdir = Path(sys.argv[1]).resolve()
    shutil.rmtree(appdir, ignore_errors=True)
    qt = Qt()  # checks PySide6 first, with install hints
    python(appdir)
    bundle_qt(appdir, qt)
    data(appdir)
    bundled = libraries(appdir)
    print(f"AppDir: Python {sys.version.split()[0]}, Qt {qt.version}, "
          f"{len(bundled)} libraries bundled")


if __name__ == "__main__":
    main()
