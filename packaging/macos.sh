#!/bin/sh
# Make the .dmg from the application made by PyInstaller.
# Usage, from the folder of the project: packaging/macos.sh dist/normia.app installers
set -eu

here=$(cd "$(dirname "$0")" && pwd)
version=$(cat "$here/generated/version.txt")
case $(uname -m) in
    arm64) computer=apple-silicon ;;
    *) computer=intel ;;
esac
mkdir -p "$2"
content=$(mktemp -d)
trap 'rm -rf "$content"' EXIT
cp -R "$1" "$content/normia.app"
ln -s /Applications "$content/Applications"
cp "$here/../LICENSE" "$content/License.txt"
hdiutil create -volname "normia $version" -srcfolder "$content" -format UDZO -ov \
    "$2/normia-$version-macos-$computer.dmg"
