#!/bin/sh
# Builds "Zucchini Blood.app" for this Mac, with everything it needs inside.
set -eu
cd "$(dirname "$0")"
export PATH="$PWD/.tools/bin:$PATH"
app="Zucchini Blood.app"
resources="$app/Contents/Resources"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$resources/assets"
blood build --release -o "$app/Contents/MacOS/ZucchiniBlood"
cp Info.plist "$app/Contents/Info.plist"
cp assets/icon.icns "$resources/icon.icns"
cp -R assets/fonts assets/images "$resources/assets/"
cp -R migrations "$resources/migrations"
codesign --force --sign - "$app"
