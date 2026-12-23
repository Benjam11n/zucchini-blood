#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="$PWD/.tools/bin:$PATH"
contents="Zucchini Blood.app/Contents"
mkdir -p "$contents/MacOS"
blood build --dev -o "$contents/MacOS/ZucchiniBlood"
cp Info.plist "$contents/Info.plist"
codesign --force --sign - "Zucchini Blood.app"
