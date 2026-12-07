#!/bin/bash
# The voice agent's light in the top strip (modules/voice/qml/AtomVoice/Horizon.qml, laid over Glimpse's band through
# the palette's `_top.overlays`), nested at the main screen's logical size in its real palette: a fake agent state
# file (under Shell.debug the light reads $XDG_CACHE_HOME/atom-voice-test/state.json, never the live agent's) walks
# idle -> listening (the wake's sparks, then the user's voice as `level`) -> thinking -> speaking (a made-up
# loudness envelope) -> a follow-up (`waiting`: the fuse) -> idle. Screenshots in $N/out: idle, wake, listening, talk,
# thinking, speak-1..3, fuse-1, fuse-2, ended. Exit 0 = all good.
#   tools/nested/test-horizon.sh [OUT_DIR]      (copies the shots there too)
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
copy_to=${1:-}
state="$HOME/.local/state/rice"
main=${ATOM_MAIN_OUTPUT:-DP-3}
[ -e "$state/palette-Virtual-0.json" ] && { echo "a palette-Virtual-0.json is already there: not touching it" >&2; exit 2; }
strip=$(python3 - "$repo" "$state" "$main" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
from atom import modules, panel
p = json.load(open(f"{sys.argv[2]}/palette-{sys.argv[3]}.json"))
p.setdefault("_floor", panel.floor(p))
p["_top"] = {"overlays": modules.top_overlays()}
open(f"{sys.argv[2]}/palette-Virtual-0.json", "w").write(json.dumps(p, indent=2) + "\n")
g = json.load(open(f"{sys.argv[2]}/glimpse.json"))
print(round(g.get("stripHeight", 8) * p.get("_topScale", 1)))
PY
)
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
say() {     # the agent's state file, as it writes it (temp file, then renamed): say STATE [level|follow-seconds]
    python3 - "$N/cache/atom-voice-test/state.json" "$@" <<'PY'
import json, math, os, sys, time
path, state = sys.argv[1], sys.argv[2]
arg = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
now = time.time()
doc = {"state": state, "muted": False, "models": "loaded", "jobs": [], "ts": now, "level": 0.0, "waiting": None}
if state == "speaking":         # ~4 s of made-up syllables, 20 a second
    env = [round(abs(math.sin(i * 0.9)) ** 0.6 * (0.55 + 0.45 * math.sin(i * 0.23) ** 2), 2) for i in range(80)]
    doc["speech"] = {"t0": round(now, 3), "hz": 20, "env": env}
elif state == "listening" and len(sys.argv) > 4:     # a follow-up: waiting `arg` seconds for a first word
    doc["waiting"] = {"since": round(now, 2), "until": round(now + arg, 2), "follow": True}
elif state == "listening":
    doc["level"] = arg
open(path + ".tmp", "w").write(json.dumps(doc))
os.replace(path + ".tmp", path)
PY
}
talk() {    # the user's voice: the agent's 80 ms frames, as levels in tenths
    for l in 0.3 0.6 0.8 0.7 0.4 0.2 0.5 0.9 0.8 0.6 0.3 0.1 0.4 0.7 0.9 0.6; do say listening $l; sleep 0.08; done
}
say idle
start_plasma 12
qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "desktops().forEach(d => { d.currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General']; d.writeConfig('Image', 'file://$WALL') })" >/dev/null
python3 "$REPO/tools/nested/bar_looks.py" "$REPO" 260 >> "$N/out/app.log" 2>&1
$F move 800 400 wait 300 move 810 410 wait 1500
mark "idle"; shot idle
say listening; sleep 0.3; shot wake; sleep 1.3; mark "listening"; shot listening
talk & tp=$!; sleep 0.75; shot talk; wait $tp
sleep 0.4; say thinking; sleep 1.4; mark "thinking"; shot thinking
say speaking; sleep 0.9; shot speak-1; sleep 0.55; shot speak-2; sleep 0.7; shot speak-3; mark "spoke"
say listening 4 follow; sleep 0.8; shot fuse-1; sleep 2.2; shot fuse-2; mark "follow-up"
say idle; sleep 2.6; mark "ended"; shot ended; sleep 2
stop_plasma
I
chmod +x "$t/inner.sh"
N=$(WALL="$wall" ATOM_NESTED_W=2227 ATOM_NESTED_H=1253 "$here/run.sh" --plasma "$t/appletsrc" "$t/inner.sh" 120 | tail -1)
L="$N/out/plasmashell.log"
fail=0
check() { if grep -q -- "$2" "$3"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
check "the strip loaded the light" 'ATOM horizon Virtual-0 phase idle' "$L"
check "it heard 'listening'" 'ATOM horizon Virtual-0 phase listening' "$L"
check "it heard 'thinking'" 'ATOM horizon Virtual-0 phase thinking' "$L"
check "it heard 'speaking'" 'ATOM horizon Virtual-0 phase speaking' "$L"
check "it lit" 'ATOM horizon Virtual-0 lit true' "$L"
check "it went out when the talk ended" 'ATOM horizon Virtual-0 lit false' "$L"
grep -E "ATOM horizon|horizon|Horizon" "$L" | grep -vE "ATOM ##" | head -30
# the strip's middle: lit while it listens, thinks and speaks; nothing under the strip ever; dark again after
python3 - "$N/out" "$strip" <<'PY' || fail=1
import sys
from PIL import Image, ImageChops, ImageStat
out, strip = sys.argv[1], int(sys.argv[2])
W = 2227
inside = (W // 2 - 220, 0, W // 2 + 220, strip)
below = (W // 2 - 220, strip + 2, W // 2 + 220, strip + 24)
def diff(name, box):
    a = Image.open(f"{out}/{name}.png").convert("RGB").crop(box)
    b = Image.open(f"{out}/idle.png").convert("RGB").crop(box)
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3
names = ("wake", "listening", "talk", "thinking", "speak-1", "speak-2", "speak-3", "fuse-1", "fuse-2", "ended")
v = {n: diff(n, inside) for n in names}
u = {n: diff(n, below) for n in names}
print("strip %d px; light in the strip's middle (change from idle):" % strip, {k: round(x, 1) for k, x in v.items()})
print("under the strip:", {k: round(x, 2) for k, x in u.items()})
bad = []
if not v["listening"] > 6: bad.append("listening isn't lit")
if not v["thinking"] > 3: bad.append("thinking isn't lit")
if not max(v["speak-1"], v["speak-2"], v["speak-3"]) > 6: bad.append("speaking isn't lit")
if not v["fuse-2"] < v["fuse-1"]: bad.append("the follow-up's fuse didn't burn down")
if not v["ended"] < 0.5: bad.append("it didn't go dark again")
if max(u.values()) > 1.0: bad.append("light spilled under the strip")
for b in bad: print("FAIL", b)
sys.exit(1 if bad else 0)
PY
[ -n "$copy_to" ] && { mkdir -p "$copy_to"; cp "$N"/out/*.png "$copy_to"/; }
echo "shots in $N/out"
exit $fail
