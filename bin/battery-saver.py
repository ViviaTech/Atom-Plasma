#!/usr/bin/env python3
"""Atom Plasma: battery saver. It exists only while the laptop runs on battery: the launcher's top bar and the
Control Center show its switch then, it refuses to start on the charger, and it ends by itself when the charger
comes back (displayd watches UPower and runs `sync`).

    battery-saver.py status     JSON: {"on": bool, "since": epoch seconds, "battery": on battery now, ...}
    battery-saver.py on         (on battery only) the power profile goes to Power Save (power-profiles-daemon:
                                the CPU's energy preference "power", the ASUS firmware profile Quiet with its lower
                                power limits and quieter fans), the keyboard lights go off (both keyboards,
                                rgb.py) and the laptop's own screen drops to its lowest refresh rate of 60 Hz or
                                more at the same resolution (kscreen-doctor; 144 -> 60). External monitors are left
                                alone: they don't run on the battery.
    battery-saver.py off        back as it was: the keyboards that were lit light up again, the laptop screen gets
                                its refresh rate back and the profile from before returns, each unless it was
                                changed meanwhile.
    battery-saver.py sync       on the charger: the saver ends. Also finishes a refresh-rate restore that had to
                                wait (the laptop screen was off, lid closed, when the saver ended). displayd runs it
                                at the session start, when the charger comes or goes and after screens change.

The laptop screen is found by kind (eDP/LVDS/DSI, KScreen "Panel"), never by connector name: on this ASUS the
panel moves between eDP-1 and eDP-2 with the GPU mode, and a rate remembered under one name was never restored
under the other. Rates are matched by resolution + Hz, not mode ids (those change when outputs come back).
The refresh rate is the one screen setting it may change (the user's choice, 2026-10-28): never brightness,
dimming, screen-off or sleep.
State: ~/.local/state/rice/battery-saver.json, replaced atomically (the launcher and Control Center watch it).
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # (bin/..: the atom package)
from atom import util  # noqa: E402
from atom.displays import INTERNAL, KSCREEN_PANEL  # noqa: E402
from atom.util import ROOT, STATE  # noqa: E402

FILE = STATE / "battery-saver.json"
RGB = ROOT / "bin/rgb.py"
POWERDEVILRC = Path.home() / ".config/powerdevilrc"
SAVER = "power-saver"
FLOOR = 59.5            # the lowest rate it goes to (60 Hz panels report 59.94 or 60.004)
SAME = 1.0              # rates closer than this are the same rate


def load():
    s = util.load_json(FILE, {})
    return s if isinstance(s, dict) else {}


def save(s):
    util.save_json(FILE, s)


# ---------------------------------------------------------------- the charger
def on_battery():
    """UPower's OnBattery: True / False, None when UPower can't be asked."""
    r = util.run("busctl", "--system", "get-property", "org.freedesktop.UPower", "/org/freedesktop/UPower",
                 "org.freedesktop.UPower", "OnBattery", quiet=True)
    return {"b true": True, "b false": False}.get(r.stdout.strip()) if r.returncode == 0 else None


# ---------------------------------------------------------------- the power profile
def profile():
    r = util.run("powerprofilesctl", "get", quiet=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def set_profile(name):
    util.run("powerprofilesctl", "set", name)


def powerdevil_ac_profile(text=None):
    """The power profile PowerDevil sets itself on the charger ([AC][Performance] PowerProfile), "" if none."""
    if text is None:
        try:
            text = POWERDEVILRC.read_text()
        except OSError:
            return ""
    group = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            group = line
        elif group == "[AC][Performance]" and line.startswith("PowerProfile="):
            return line.split("=", 1)[1].strip()
    return ""


# ---------------------------------------------------------------- the laptop screen
def size_of(mode):
    s = mode.get("size") or {}
    return [int(s.get("width") or 0), int(s.get("height") or 0)]


def find_panel(kscreen):
    """The laptop's own screen if it is on: (connector, current mode, modes), else None (pure)."""
    for o in kscreen.get("outputs", []):
        internal = o.get("name", "").startswith(INTERNAL) or o.get("type") == KSCREEN_PANEL
        if internal and o.get("connected") and o.get("enabled"):
            modes = o.get("modes") or []
            cur = next((m for m in modes if m.get("id") == o.get("currentModeId")), None)
            if cur:
                return o["name"], cur, modes
    return None


def slower(cur, modes):
    """The lowest rate of FLOOR Hz or more at the current resolution, below the current one (None if none)."""
    low = [m for m in modes if size_of(m) == size_of(cur) and FLOOR <= m["refreshRate"] < cur["refreshRate"] - SAME]
    return min(low, key=lambda m: m["refreshRate"]) if low else None


def back_to(cur, modes, saved):
    """The mode to restore, or None when there is nothing to do: the resolution or rate was changed since the
    saver set it (the user's choice then), or it is already back."""
    if size_of(cur) != list(saved.get("size") or []) or abs(cur["refreshRate"] - float(saved.get("set") or 0)) > SAME:
        return None
    same = [m for m in modes if size_of(m) == size_of(cur)]
    if not same:
        return None
    best = min(same, key=lambda m: abs(m["refreshRate"] - float(saved.get("was") or 0)))
    return None if best.get("id") == cur.get("id") else best


def kscreen():
    r = util.run("kscreen-doctor", "-j", quiet=True)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def set_mode(name, mode_id):
    util.run("kscreen-doctor", f"output.{name}.mode.{mode_id}")


def slow_panel():
    """The laptop screen down to its slowest rate: {"size", "was", "set"} or None (off, or already slow)."""
    p = find_panel(kscreen())
    if not p:
        return None
    name, cur, modes = p
    low = slower(cur, modes)
    if not low:
        return None
    set_mode(name, low["id"])
    return {"size": size_of(cur), "was": round(cur["refreshRate"], 2), "set": round(low["refreshRate"], 2),
            "connector": name}


def restore_panel(saved):
    """Its rate back. False when the laptop screen is off now (try again at the next sync)."""
    p = find_panel(kscreen())
    if not p:
        return False
    name, cur, modes = p
    m = back_to(cur, modes, saved)
    if m:
        set_mode(name, m["id"])
        util.log("battery saver: %s back to %s", name, m.get("name"))
    return True


# ---------------------------------------------------------------- keyboards
def lit_keyboards():
    """The keyboards whose lighting is on in rgb.py's settings (plugged in or not: one unplugged now
    stays off when it comes back, until the saver ends)."""
    r = util.run(sys.executable, str(RGB), "status")
    try:
        return [d["id"] for d in json.loads(r.stdout)["devices"] if d["settings"].get("on")]
    except (ValueError, KeyError, TypeError):
        return []


def lights(ids, on):
    for dev in ids:
        util.run(sys.executable, str(RGB), "set", dev, "--on", "true" if on else "false")


# ---------------------------------------------------------------- on / off / sync
def legacy_panel(s):
    """The panel's entry from the old state format ({"screens": {connector: ["WxH@was", "WxH@set"]}})."""
    for conn, pair in (s.get("screens") or {}).items():
        if conn.startswith(INTERNAL) and isinstance(pair, list) and len(pair) >= 2:
            a, b = (re.fullmatch(r"(\d+)x(\d+)@([\d.]+)", str(x)) for x in pair[:2])
            if a and b:
                return {"size": [int(a[1]), int(a[2])], "was": float(a[3]), "set": float(b[3])}
    return None


def turn_on():
    s = load()
    if s.get("on"):
        return
    if on_battery() is not True:
        util.log("battery saver: not on battery, stays off")
        print("not on battery: the battery saver works only while the laptop runs on its battery", file=sys.stderr)
        sys.exit(2)
    if s.get("pending"):                    # an old restore that never happened: the panel's rate as it was
        restore_panel(s["pending"])
    was = profile()
    keyboards = lit_keyboards()
    if was and was != SAVER:
        set_profile(SAVER)
    lights(keyboards, False)
    panel = slow_panel()
    save({"on": True, "since": int(time.time()), "profile": was, "keyboards": keyboards, "panel": panel})
    util.log("battery saver on (profile was %s, lights off: %s, screen: %s)", was or "?",
             ", ".join(keyboards) or "none",
             f"{panel['connector']} {panel['was']:g} -> {panel['set']:g} Hz" if panel else "unchanged")


def turn_off(plugged=False):
    s = load()
    if not s.get("on"):
        return
    was = s.get("profile") or ""
    if was and was != SAVER:
        if plugged and not powerdevil_ac_profile():
            time.sleep(1.5)                 # (PowerDevil may still be switching profiles for the charger)
        if not (plugged and powerdevil_ac_profile()) and profile() == SAVER:
            set_profile(was)
    lights(s.get("keyboards") or [], True)
    panel = s.get("panel") or legacy_panel(s)
    pending = panel if panel and not restore_panel(panel) else None
    save({"on": False, "since": int(time.time()), **({"pending": pending} if pending else {})})
    util.log("battery saver off%s%s", " (plugged in)" if plugged else "",
             ", the screen's rate waits for the laptop screen" if pending else "")


def sync():
    s = load()
    if s.get("on"):
        if on_battery() is False:
            turn_off(plugged=True)
    elif s.get("pending") and restore_panel(s["pending"]):
        save({"on": False, "since": s.get("since") or int(time.time())})


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "status"
    if cmd == "status":
        print(json.dumps({"on": False, **load(), "battery": on_battery()}))
        return
    if cmd not in ("on", "off", "sync"):
        sys.exit(__doc__)
    util.hold_lock("battery-saver")     # the launcher, Control Center and displayd may all ask at once
    if cmd == "on":
        turn_on()
    elif cmd == "off":
        turn_off()
    else:
        sync()


if __name__ == "__main__":
    main()
