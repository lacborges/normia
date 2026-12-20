#!/bin/sh
# Make the .AppImage from the folder made by PyInstaller.
# Usage: packaging/appimage.sh dist/normia installers path/to/appimagetool-x86_64.AppImage
#
# The tool is not downloaded here. Get version 1.9.1 once from
# https://github.com/AppImage/appimagetool/releases and keep it. It runs in a closed box
# (bubblewrap) without network and without access to the files of the user.
set -eu

checksum=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0

program=$(realpath "$1")
mkdir -p "$2"
target=$(realpath "$2")
tool=$(realpath "$3")
here=$(cd "$(dirname "$0")" && pwd)
version=$(cat "$here/generated/version.txt")
echo "$checksum  $tool" | sha256sum --check --quiet
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

app="$work/normia.AppDir"
mkdir "$app"
cp -a "$program" "$app/program"
cp "$here/normia.desktop" "$here/generated/normia.png" "$here/../LICENSE" "$app/"
cat > "$app/AppRun" <<'RUN'
#!/bin/sh
exec "$(dirname "$(readlink -f "$0")")/program/normia" "$@"
RUN
chmod +x "$app/AppRun"
cp "$tool" "$work/tool"
chmod +x "$work/tool"

box() {
    bwrap --unshare-all --die-with-parent --clearenv --setenv PATH /usr/bin:/bin \
        --setenv ARCH x86_64 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib \
        --symlink usr/lib64 /lib64 --proc /proc --dev /dev --tmpfs /tmp \
        --bind "$work" /work --chdir /work "$@"
}

# The tool is an AppImage itself. Its first part is the starter that ours needs as well, so
# nothing else has to be downloaded.
head -c "$(box ./tool --appimage-offset)" "$tool" > "$work/runtime"
box ./tool --appimage-extract-and-run --no-appstream --runtime-file runtime \
    normia.AppDir normia.AppImage
mv "$work/normia.AppImage" "$target/normia-$version-x86_64.AppImage"
