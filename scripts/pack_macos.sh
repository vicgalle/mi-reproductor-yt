#!/bin/sh
set -eu

proyecto=$(cd "$(dirname "$0")/.." && pwd)
destino="$proyecto/dist/macos"
mkdir -p "$destino"
temporal=$(mktemp -d "$destino/.pack.XXXXXX")
trap 'rm -rf "$temporal"' EXIT

# flet pack usa build/ y dist/ del directorio actual para sus temporales.
cd "$temporal"
config="$proyecto/pyproject.toml"
version=$(python -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["project"]["version"])' "$config")
bundle=$(python -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["tool"]["flet"]["macos"]["bundle_id"])' "$config")
flet pack "$proyecto/main.py" --name "AR Player" --product-name "AR Player" \
    --icon "$proyecto/assets/icon.png" --product-version "$version" --bundle-id "$bundle" --add-data "$proyecto/assets:assets" --yes -- --copy-metadata rubicon-objc

app="dist/AR Player.app"
# Flet aplica la versión al cliente interior. Finder lee la del lanzador.
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $version" "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
# Sustituir el paquete completo. Si se mezclan las dos versiones, los
# recursos de la firma anterior (por ejemplo, el icono) invalidan la nueva.
if [ -d "$destino/AR Player.app" ]; then
    mv "$destino/AR Player.app" "$temporal/anterior.app"
fi
if ! mv "$app" "$destino/AR Player.app"; then
    if [ -d "$temporal/anterior.app" ]; then
        mv "$temporal/anterior.app" "$destino/AR Player.app"
    fi
    exit 1
fi
