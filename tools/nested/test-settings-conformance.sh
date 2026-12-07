#!/bin/bash
# Conformance test for Atom Settings' skin across EVERY installed KDE QML settings page.
# Discovers QML KCMs at runtime (never hardcoded), loads each in the nested KWin session
# twice (baseline --no-skin vs full Atom skin), and fails if the skin breaks or falls back
# on any page that loads in KDE.
#
#   tools/nested/test-settings-conformance.sh [kcm_id ...]
#   OUT=/tmp/conformance tools/nested/test-settings-conformance.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
bin=${ATOM_SETTINGS_BIN:-$HOME/.local/bin/atom-settings}
out=${OUT:-$HOME/.cache/rice/settings-conformance}

if [ ! -x "$bin" ]; then
    echo "atom-settings not built at $bin — run pkg/atom-settings/build.sh first" >&2
    exit 1
fi

if [ $# -gt 0 ]; then
    ids="$*"
else
    ids=$(find /usr/lib/qt6/plugins/plasma/kcms/systemsettings -maxdepth 1 -name '*.so' -printf '%f\n' \
        | sed 's/\.so$//' | sort | tr '\n' ' ')
fi

mkdir -p "$out"
inner=$(mktemp -p "$out" --suffix=.sh)
trap 'rm -f "$inner"' EXIT

export CONFORMANCE_BIN="$bin" CONFORMANCE_IDS="$ids" CONFORMANCE_OUT="$out" CONFORMANCE_REPO="$repo"
cat > "$inner" <<'INNER'
#!/bin/bash
source "$ATOM_NESTED/env.sh"
mkdir -p "$N/state/rice" "$N/data/union/styles/atom"
# Provide a real palette so SkinTheme & Union CSS generate cleanly inside the scratch XDG dir
for f in palette.json palette-HDMI-A-1.json palette-eDP-1.json; do
    if [ -f "$HOME/.local/state/rice/$f" ]; then
        cp "$HOME/.local/state/rice/$f" "$N/state/rice/palette.json"
        cp "$HOME/.local/state/rice/$f" "$N/state/rice/palette-Virtual-0.json"
        break
    fi
done

for mode in kde skin; do
    mkdir -p "$CONFORMANCE_OUT/$mode"
    for m in $CONFORMANCE_IDS; do
        extra=()
        if [ "$mode" = "kde" ]; then
            extra+=(--no-skin)
        fi
        timeout 25 "$CONFORMANCE_BIN" "${extra[@]}" --conformance "$m" --width 1112 --height 760 \
            > "$CONFORMANCE_OUT/$mode/$m.log" 2>&1
        echo "exit $?" >> "$CONFORMANCE_OUT/$mode/$m.log"
    done
done
INNER
chmod +x "$inner"

ATOM_NESTED_W=2560 ATOM_NESTED_H=1440 ATOM_NESTED_SCALE=1.15 "$here/run.sh" "$inner" 1800

python3 - "$out" <<'EOF'
import re
import sys
from pathlib import Path

out = Path(sys.argv[1])
rows, broken, fallbacks = [], [], []

for log in sorted((out / "skin").glob("*.log")):
    m = log.stem

    def parse(mode):
        p = out / mode / f"{m}.log"
        t = p.read_text(errors="replace") if p.exists() else ""
        load_ok = f"LOAD_OK {m}" in t
        fb = f"LOAD_OK {m} FALLBACK" in t
        fail_m = re.search(r"LOAD_FAIL [^:]+: (.*)", t)
        code_m = re.search(r"exit (\d+)", t)
        warns = sorted({
            l.strip() for l in t.splitlines()
            if "qml/AtomSettings/skin/" in l and "SWAP " not in l
        })
        code = code_m.group(1) if code_m else "?"
        ok = load_ok and code == "0"
        why = fail_m.group(1)[:120] if fail_m else f"exit {code}"
        return ok, fb, why, warns

    k_ok, _, k_why, _ = parse("kde")
    s_ok, s_fb, s_why, warns = parse("skin")
    if k_ok and not s_ok:
        mark = "SKIN BREAKS IT"
        broken.append(m)
    elif s_fb:
        mark = "FALLBACK (unskinned)"
        fallbacks.append(m)
    elif s_ok:
        mark = "ok"
    else:
        mark = "fails in KDE too"
    line = f"{m:34} kde {'ok' if k_ok else 'FAIL':4}  skin {'ok' if s_ok else 'FAIL':4}  {mark}"
    if not s_ok:
        line += f"  ({s_why})"
    if warns:
        line += "".join(f"\n    {w}" for w in warns[:5])
    rows.append(line)

total = len(rows)
ok_cnt = sum(1 for r in rows if "  skin ok  " in r and "FALLBACK" not in r)
summary = (
    f"{ok_cnt}/{total} pages load cleanly with skin; "
    f"fallbacks: {', '.join(fallbacks) or 'none'}; "
    f"broken by skin: {', '.join(broken) or 'none'}"
)
(out / "summary.txt").write_text(summary + "\n\n" + "\n".join(rows) + "\n")
print(summary)
for r in rows:
    if "ok" not in r or "\n" in r:
        print(r)
sys.exit(1 if broken or fallbacks else 0)
EOF
