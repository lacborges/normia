#!/bin/sh
# Make the .deb package from the folder made by PyInstaller.
# Usage, from the folder of the project: packaging/linux.sh dist/normia installers
set -eu

program=$(realpath "$1")
mkdir -p "$2"
target=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
version=$(cat "$here/generated/version.txt")
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT

mkdir -p "$root/DEBIAN" "$root/opt" "$root/usr/bin" "$root/usr/share/applications" \
    "$root/usr/share/icons/hicolor/256x256/apps" "$root/usr/share/doc/normia"
cp -a "$program" "$root/opt/normia"
ln -s /opt/normia/normia "$root/usr/bin/normia"
cp "$here/normia.desktop" "$root/usr/share/applications/"
cp "$here/generated/normia.png" "$root/usr/share/icons/hicolor/256x256/apps/normia.png"
cp "$here/../LICENSE" "$root/usr/share/doc/normia/copyright"
cat > "$root/DEBIAN/control" <<CONTROL
Package: normia
Version: $version
Section: editors
Priority: optional
Architecture: amd64
Installed-Size: $(du -sk "$root/opt" | cut -f1)
Depends: libc6 (>= 2.34), libstdc++6, libgcc-s1, zlib1g, libzstd1, libbrotli1, libglib2.0-0t64 | libglib2.0-0, libgssapi-krb5-2, libdbus-1-3, libfontconfig1, libfreetype6, libegl1, libgl1, libx11-6, libx11-xcb1, libxkbcommon0, libxkbcommon-x11-0, libxcb1, libxcb-cursor0, libxcb-glx0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render0, libxcb-render-util0, libxcb-shape0, libxcb-shm0, libxcb-sync1, libxcb-util1, libxcb-xfixes0, libxcb-xkb1, libwayland-client0, libwayland-cursor0, libwayland-egl1
Maintainer: normia <noreply@normia.invalid>
Description: Editor and follow-up tool for technical standards
 Write standards paragraph by paragraph, import drafts and committee comments from
 Word, and follow the evolution of the text.
CONTROL
chmod -R u+rwX,go+rX,go-w "$root"
dpkg-deb --build --root-owner-group "$root" "$target/normia_${version}_amd64.deb"
