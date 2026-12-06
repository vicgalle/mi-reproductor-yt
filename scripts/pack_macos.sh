#!/bin/sh
set -eu

proyecto=$(cd "$(dirname "$0")/.." && pwd)
temporal=$(mktemp -d)
trap 'rm -rf "$temporal"' EXIT

# flet pack usa build/ y dist/ del directorio actual para sus temporales.
cd "$temporal"
config="$proyecto/pyproject.toml"
version=$(python -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["project"]["version"])' "$config")
bundle=$(python -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["tool"]["flet"]["macos"]["bundle_id"])' "$config")
flet pack "$proyecto/main.py" --name "AR Player" --product-name "AR Player" \
    --product-version "$version" --bundle-id "$bundle" --add-data "$proyecto/assets:assets" --yes -- --copy-metadata rubicon-objc

app="dist/AR Player.app"
# Flet aplica la versión al cliente interior. Finder lee la del lanzador.
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $version" "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir -p "$proyecto/dist/macos"
ditto "$app" "$proyecto/dist/macos/AR Player.app"
