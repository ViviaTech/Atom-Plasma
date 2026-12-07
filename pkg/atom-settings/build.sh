#!/bin/sh
# Build Atom Settings and install it for this user (no root): ~/.local/bin/atom-settings.
# Override destination directory for tests with ATOM_SETTINGS_DEST=/path/to/dir.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
dest="${ATOM_SETTINGS_DEST:-$HOME/.local/bin}"
cmake -S "$here" -B "$here/build" -G Ninja -Wno-author -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON >/dev/null
cmake --build "$here/build"
mkdir -p "$dest"
# Atomic replace so a running atom-settings process is never overwritten in place
cp "$here/build/atom-settings" "$dest/.atom-settings.new"
chmod +x "$dest/.atom-settings.new"
mv -f "$dest/.atom-settings.new" "$dest/atom-settings"
echo "installed: $dest/atom-settings"
