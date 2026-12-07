#!/bin/bash
# Capture 1906x1100 window screenshots of Atom Settings in the nested KWin session
# at 2560x1440 @1.15 for side-by-side comparison against atom-lab/guide/01-14.
#
#   tools/nested/look-settings.sh [OUTDIR] [page_specs...]
#
# Default specs capture: home, kcm_kscreen, kcm_pulseaudio, kcm_nightlight,
# kcm_keyboard, kcm_screenlocker, atom_features, atom_theme, kcm_networkmanagement, search:night
# Set ATOM_PALETTE=/path/to/palette.json to test a specific (e.g. light) palette.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
bin=${ATOM_SETTINGS_BIN:-$HOME/.local/bin/atom-settings}
out=${1:-$HOME/.cache/rice/settings-shots}
[ $# -gt 0 ] && shift

if [ ! -x "$bin" ]; then
    echo "atom-settings not built at $bin — run pkg/atom-settings/build.sh first" >&2
    exit 1
fi

if [ $# -gt 0 ]; then
    specs="$*"
else
    specs="home kcm_kscreen kcm_pulseaudio kcm_nightlight kcm_keyboard kcm_screenlocker atom_features atom_theme atom_manager kcm_networkmanagement search:night"
fi

mkdir -p "$out"
inner=$(mktemp -p "$out" --suffix=.sh)
trap 'rm -f "$inner"' EXIT

export LOOK_BIN="$bin" LOOK_OUT="$out" LOOK_SPECS="$specs" LOOK_REPO="$repo" LOOK_PAL="${ATOM_PALETTE:-}"
cat > "$inner" <<'INNER'
#!/bin/bash
source "$ATOM_NESTED/env.sh"
mkdir -p "$N/state/rice" "$N/data/union/styles/atom"

pal_src=""
if [ -n "$LOOK_PAL" ] && [ -f "$LOOK_PAL" ]; then
    pal_src="$LOOK_PAL"
else
    for f in palette-HDMI-A-1.json palette-eDP-1.json palette.json; do
        if [ -f "$HOME/.local/state/rice/$f" ]; then
            pal_src="$HOME/.local/state/rice/$f"
            break
        fi
    done
fi
if [ -n "$pal_src" ]; then
    cp "$pal_src" "$N/state/rice/palette.json"
    cp "$pal_src" "$N/state/rice/palette-Virtual-0.json"
fi

# Also keep real ~/.local/state/rice/palette-Virtual-0.json untouched; point RicePalette?
# Note: RicePalette reads $HOME/.local/state/rice/palette-<output>.json directly, whereas C++ SkinTheme reads XDG_STATE_HOME.
for spec in $LOOK_SPECS; do
    name="${spec//:/_}"
    args=(--width 1906 --height 1100 --grab "$LOOK_OUT/$name.png" --grab-ms 2600)
    case "$spec" in
        home)       args+=(--group input-devices) ;;
        search:*)   args+=(--search "${spec#search:}") ;;
        group:*)    args+=(--group "${spec#group:}") ;;
        *)          args+=("$spec") ;;
    esac
    echo "=== Capturing $spec -> $LOOK_OUT/$name.png ==="
    timeout 30 "$LOOK_BIN" "${args[@]}" > "$LOOK_OUT/$name.log" 2>&1 || true
done
INNER
chmod +x "$inner"

ATOM_NESTED_W=2560 ATOM_NESTED_H=1440 ATOM_NESTED_SCALE=1.15 "$here/run.sh" "$inner" 400
ls -la "$out"/*.png 2>/dev/null || echo "No PNGs generated; check logs in $out"
