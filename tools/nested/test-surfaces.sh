#!/bin/bash
# The surfaces that exist only where they can be used (Shell.near), in a nested Plasma on two screens: until
# KWin's islands script has spoken every screen has its sheet and its Glimpse shelf; after, only the pointer's,
# the islands' and the active window's; a panel asked for on a screen without them still opens there, takes the
# keyboard; a pointer arriving maps them at once. Exit 0 = all good.
set -u
here=$(cd "$(dirname "$0")" && pwd)
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
panel() {   # panel containment $1 on screen $2, applets from $1*10
    local c=$1 s=$2 a=$(( $1 * 10 ))
    cat <<A
[Containments][$c]
activityId=
formfactor=2
immutability=1
lastScreen=$s
location=4
plugin=org.kde.panel
wallpaperplugin=org.kde.image

[Containments][$c][Applets][$((a+1))]
immutability=1
plugin=com.viviatech.glimpse

[Containments][$c][Applets][$((a+2))]
immutability=1
plugin=org.kde.plasma.panelspacer

[Containments][$c][Applets][$((a+3))]
immutability=1
plugin=com.atom.test.islanda

[Containments][$c][Applets][$((a+4))]
immutability=1
plugin=com.viviatech.shell

[Containments][$c][General]
AppletOrder=$((a+1));$((a+2));$((a+3));$((a+4))

A
}
desk() {    # a desktop per screen: without them Plasma puts both panels on the first screen
    printf '[Containments][%s]\nactivityId=\nformfactor=0\nimmutability=1\nlastScreen=%s\nlocation=0\nplugin=org.kde.plasma.folder\nwallpaperplugin=org.kde.image\n\n' "$1" "$2"
}
{ panel 1 0; panel 2 1; desk 3 0; desk 4 1; } > "$t/appletsrc"
cat > "$t/inner.sh" <<'I'
#!/bin/bash
source "$ATOM_NESTED/env.sh"
start_plasma 7
# which screens have a sheet (the overlay as tall as the screen) and a shelf (a few hundred px, top)
list() {
    python3 -c "
import sys, json; sys.dont_write_bytecode = True; sys.path.insert(0, '$REPO')
from atom import kwinscript
js = 'var o=[];workspace.windowList().filter(w=>w.pid===$PLASMA_PID&&w.output).forEach(w=>o.push([w.output.name,Math.round(w.width),Math.round(w.height),Math.round(w.y),w.layer]));answer(JSON.stringify(o))'
wins = json.loads(kwinscript.run(js, answer=True, timeout=5))
pick = lambda ok: ','.join(sorted({n[-1] for n, w, h, y, layer in wins if w > 1000 and ok(h, y, layer)})) or '-'
print('sheet=' + pick(lambda h, y, layer: h >= 860 and layer > 3), 'shelf=' + pick(lambda h, y, layer: 150 < h < 800 and y < 100))
"
}
note() { echo "$1 $(list)" >> "$N/out/state.log"; mark "$1"; }
bar() { qdbus6 org.kde.plasmashell /Atom org.viviatech.Atom.Post bar "{\"screen\":\"$1\",\"pointer\":\"$2\",\"covered\":[],\"cover\":[]}" >/dev/null 2>&1; }
for i in $(seq 30); do [ "$(grep -c 'island a at' "$L")" -ge 2 ] && break; sleep 0.3; done
note start
# the user's window on the second screen, the pointer and the islands said to be there
$F move 2400 450 wait 300
qml6 "$REPO/tools/nested/app.qml" >> "$N/out/app.log" 2>&1 & app=$!
sleep 2; $F move 2400 450 click wait 400
bar Virtual-1 Virtual-1; sleep 6; note away
# the first screen's island, whose sheet isn't there
A=$(grep 'island a at' "$L" | sed -E 's/.*"x":([0-9.]+),"y":([0-9.]+),"width":([0-9.]+),"height":([0-9.]+).*/\1 \2 \3 \4/' | awk '$1 < 1600 { printf "%d %d", $1 + $3 / 2, $2 + $4 / 2; exit }')
$F move $A click wait 1200; note opened; shot opened
$F type "hello" wait 400
$F key 1 wait 900
sleep 6; note closed
$F move 2400 450 click wait 300 type "b" wait 500
bar Virtual-0 Virtual-0; sleep 0.5; note arrived
notify-send -a Test "A card" "on the first screen" >/dev/null 2>&1; sleep 2; shot card
sleep 6; note settled
kill $app; sleep 7; note nowindow
stop_plasma
I
chmod +x "$t/inner.sh"
N=$(ATOM_NESTED_OUTPUTS=2 "$here/run.sh" --plasma "$t/appletsrc" "$t/inner.sh" 120 | tail -1)
L="$N/out/plasmashell.log"
cat "$N/out/state.log"
fail=0
check() { if grep -q -- "$2" "$3"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
check "every screen until KWin speaks"                     '^start sheet=0,1 shelf=0,1$'   "$N/out/state.log"
check "only where the pointer and the window are"          '^away sheet=1 shelf=1$'        "$N/out/state.log"
check "a panel brings the sheet to its screen"             '^opened sheet=0,1 shelf=1$'    "$N/out/state.log"
check "the panel took the keyboard"                        'demo typed "hello"'            "$L"
check "closed, that screen lets go again"                  '^closed sheet=1 shelf=1$'      "$N/out/state.log"
check "the window takes typing again with a click"         'app typed "b"'                 "$N/out/app.log"
check "an arriving pointer maps both at once"              '^arrived sheet=0,1 shelf=0,1$' "$N/out/state.log"
check "the active window's screen keeps them"              '^settled sheet=0,1 shelf=0,1$' "$N/out/state.log"
check "no window left there: it lets go"                   '^nowindow sheet=0 shelf=0$'    "$N/out/state.log"
if grep -E "(TypeError|ReferenceError|Cannot assign|is not a function)" "$L" | grep -i -E "SheetWindow|Shelf|Toasts|Shell.qml"; then fail=1; fi
echo "logs: $N/out"
exit $fail
