#!/bin/bash
# The voice agent's light on the bar (modules/voice/qml/AtomVoice/Horizon.qml, loaded by the bar's shell host
# through the palette's `_bar.overlays`), nested at the main screen's logical size in its real palette: a fake
# agent state file (under Shell.debug the light reads $XDG_CACHE_HOME/atom-voice-test/state.json, never the
# live agent's) walks idle -> listening -> speaking (a made-up loudness envelope) -> thinking -> idle, then
# listening again over a maximized window (the docked bar). Screenshots in $N/out: idle, listening, speak-1..3,
# thinking, ended, docked. Exit 0 = all good.
#   tools/nested/test-horizon.sh [OUT_DIR]      (copies the shots there too)
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
copy_to=${1:-}
state="$HOME/.local/state/rice"
main=${ATOM_MAIN_OUTPUT:-DP-3}
[ -e "$state/palette-Virtual-0.json" ] && { echo "a palette-Virtual-0.json is already there: not touching it" >&2; exit 2; }
python3 - "$repo" "$state" "$main" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
from atom import modules, panel
p = json.load(open(f"{sys.argv[2]}/palette-{sys.argv[3]}.json"))
p.setdefault("_floor", panel.floor(p))
p["_bar"] = {"overlays": modules.bar_overlays()}
open(f"{sys.argv[2]}/palette-Virtual-0.json", "w").write(json.dumps(p, indent=2) + "\n")
PY
trap 'rm -f "$state/palette-Virtual-0.json"' EXIT

wall=$(python3 -c "import json; print(json.load(open('$state/palette-$main.json'))['_wallpaper'])")
t=$(mktemp -d)
source "$here/bar-applets.sh"
bar_applets 0 1 30 "$wall" "preferred://filemanager,applications:org.kde.konsole.desktop" > "$t/appletsrc"
# (the test island turns Shell.debug on: the light then reads the test's state file)
printf '[Containments][1][Applets][99]\nimmutability=1\nplugin=com.atom.test.islanda\n\n' >> "$t/appletsrc"
sed -i '0,/^\[Containments\]\[1\]\[General\]/{n;s/^AppletOrder=\(.*\)/AppletOrder=\1;99/}' "$t/appletsrc"

cat > "$t/inner.sh" <<'I'
#!/bin/bash
source "$ATOM_NESTED/env.sh"
printf '[PlasmaViews][Panel 1]\nfloating=0\n\n[PlasmaViews][Panel 1][Defaults]\nthickness=52\n\n' > "$N/config/plasmashellrc"
mkdir -p "$N/cache/atom-voice-test"
say() {     # the agent's state file, as it writes it (temp file, then renamed)
    python3 - "$N/cache/atom-voice-test/state.json" "$@" <<'PY'
import json, math, os, sys, time
path, state = sys.argv[1], sys.argv[2]
doc = {"state": state, "muted": False, "models": "loaded", "jobs": [], "ts": time.time()}
if state == "speaking":         # ~4 s of made-up syllables, 20 a second
    env = [round(abs(math.sin(i * 0.9)) ** 0.6 * (0.55 + 0.45 * math.sin(i * 0.23) ** 2), 2) for i in range(80)]
    doc["speech"] = {"t0": round(time.time(), 3), "hz": 20, "env": env}
open(path + ".tmp", "w").write(json.dumps(doc))
os.replace(path + ".tmp", path)
PY
}
say idle
start_plasma 12
qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "desktops().forEach(d => { d.currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General']; d.writeConfig('Image', 'file://$WALL') })" >/dev/null
python3 "$REPO/tools/nested/bar_looks.py" "$REPO" 260 >> "$N/out/app.log" 2>&1
$F move 800 400 wait 300 move 810 410 wait 1500
mark "idle"; shot idle
say listening; sleep 1.6; mark "listening"; shot listening
say speaking; sleep 0.9; shot speak-1; sleep 0.55; shot speak-2; sleep 0.7; shot speak-3; mark "spoke"
say thinking; sleep 1.4; mark "thinking"; shot thinking
say idle; sleep 2.2; mark "ended"; shot ended
# docked: a maximized window ends on the bar's top edge, and the light rests there
kw() { python3 -c "import sys; sys.path.insert(0, sys.argv[2]); from atom import kwinscript; print(kwinscript.run(sys.argv[1], answer=True))" "$1" "$REPO"; }
qml6 "$REPO/tools/nested/app.qml" >> "$N/out/app.log" 2>&1 & app=$!
sleep 2
kw 'workspace.windowList().filter(w => w.caption === "user app").forEach(w => w.setMaximize(true, true)); answer("maximized")' >> "$N/out/app.log"
sleep 1.5
say listening; sleep 1.6; mark "docked"; shot docked
say idle; sleep 1.5
kill $app; stop_plasma
I
chmod +x "$t/inner.sh"
N=$(WALL="$wall" ATOM_NESTED_W=2227 ATOM_NESTED_H=1253 "$here/run.sh" --plasma "$t/appletsrc" "$t/inner.sh" 120 | tail -1)
L="$N/out/plasmashell.log"
fail=0
check() { if grep -q -- "$2" "$3"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
check "the shell host loaded the light" 'ATOM horizon Virtual-0 phase idle' "$L"
check "it heard 'listening'" 'ATOM horizon Virtual-0 phase listening' "$L"
check "it heard 'speaking'" 'ATOM horizon Virtual-0 phase speaking' "$L"
check "it mapped" 'ATOM horizon Virtual-0 mapped true' "$L"
check "it unmapped when the talk ended" 'ATOM horizon Virtual-0 mapped false' "$L"
grep -E "ATOM horizon|horizon|Horizon" "$L" | grep -vE "ATOM ##" | head -30
# the strip just above the bar's middle: it changes while listening and speaking, and is back as it was after
python3 - "$N/out" "$L" <<'PY' || fail=1
import re, sys
from PIL import Image, ImageChops, ImageStat
out, log = sys.argv[1], open(sys.argv[2]).read()
m = re.findall(r"ATOM horizon Virtual-0 mapped true bottom (\d+) height (\d+)", log)
bottom = int(m[0][0]) if m else 52
W, H = 2227, 1253
box = (W // 2 - 60, H - bottom - 10, W // 2 + 60, H - bottom)
def crop(name):
    return Image.open(f"{out}/{name}.png").convert("RGB").crop(box)
idle = crop("idle")
v = {n: sum(ImageStat.Stat(ImageChops.difference(crop(n), idle)).mean) / 3
     for n in ("listening", "speak-1", "speak-2", "speak-3", "thinking", "ended")}
print("change from idle above the bar's middle:", {k: round(x, 1) for k, x in v.items()})
bad = []
if not v["listening"] > 8: bad.append("listening isn't lit")
if not max(v["speak-1"], v["speak-2"], v["speak-3"]) > 8: bad.append("speaking isn't lit")
if not v["ended"] < 1: bad.append("it didn't go dark again")
for b in bad: print("FAIL", b)
sys.exit(1 if bad else 0)
PY
[ -n "$copy_to" ] && { mkdir -p "$copy_to"; cp "$N"/out/*.png "$copy_to"/; }
echo "shots in $N/out"
exit $fail
