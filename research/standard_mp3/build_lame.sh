#!/bin/sh
# Standalone research build; the original upstream archive remains byte-identical.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
build=${1:-"$here/build"}
archive="$here/vendor/lame-3.100.tar.gz"
expected=ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e
if command -v sha256sum >/dev/null 2>&1; then
    printf '%s  %s\n' "$expected" "$archive" | sha256sum -c -
elif command -v shasum >/dev/null 2>&1; then
    printf '%s  %s\n' "$expected" "$archive" | shasum -a 256 -c -
else
    echo "SHA-256 checker required (sha256sum or shasum)" >&2
    exit 1
fi
mkdir -p "$build"
test ! -e "$build/lame-3.100" || { echo "Choose an unused build directory" >&2; exit 1; }
tar -xzf "$archive" -C "$build"
cd "$build/lame-3.100"
patch -p1 < "$here/wde-lame.patch"
./configure --disable-shared --enable-static
make -j "${JOBS:-4}"
printf '\nBuilt: %s/frontend/lame\n' "$PWD"
