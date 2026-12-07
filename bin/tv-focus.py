#!/usr/bin/env python3
"""Atom Plasma: TV focus mode. Disables every non-TV display via kscreen-doctor so the TV takes the stage
(real hardware standby on the desk monitors, no wake-on-input, cursor confined to the TV), then restores the
exact multi-monitor layout and window placements when you exit.

    tv-focus.py status                          JSON: active state, detected TV, other displays, saved windows
    tv-focus.py on [--tv ID|CONN|NAME]          disable all non-TV displays (enabling the TV if it was connected
                   [--keep-windows] [--rgb]     but off); snapshots and tucks away non-TV windows unless
                                                --keep-windows; --rgb also darkens keyboard lighting (rgb.py)
    tv-focus.py off [--no-windows]              re-enable saved displays atomically (mode, position, scale,
                                                rotation, priority) and put saved windows & keyboards back
    tv-focus.py toggle [on/off options]         flip between on and off
    tv-focus.py sync                            safety check (displayd runs it after screen changes and at
                                                session start): restores desk displays if the TV disconnects,
                                                or clears state if you re-enabled the other screens manually

Displays are matched by EDID identity (atom/displays.py) first, falling back to connector name, so connector
changes across GPU modes or docks don't break restore. A default TV can be pinned in settings.json under
{"tv_focus": {"tv": "<display id or connector>", "rgb": false}}.
State: ~/.local/state/rice/tv-focus.json, replaced atomically.
"""
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # (bin/..: the atom package)
from atom import displays, kwinscript, util  # noqa: E402
from atom.displays import Display, INTERNAL, KSCREEN_PANEL  # noqa: E402
from atom.util import ROOT, STATE  # noqa: E402

FILE = STATE / "tv-focus.json"
RGB = ROOT / "bin/rgb.py"
ROTATIONS = {
    1: "none",
    2: "left",
    4: "inverted",
    8: "right",
    16: "flipped",
    32: "flipped90",
    64: "flipped180",
    128: "flipped270",
}


@dataclass
class ConnectedOutput:
    display: Display
    enabled: bool
    priority: int
    current_mode_id: str
    modes: list
    preferred_modes: list

    @property
    def connector(self):
        return self.display.connector

    @property
    def id(self):
        return self.display.id

    @property
    def name(self):
        return self.display.name

    @property
    def label(self):
        return self.display.label

    @property
    def is_tv(self):
        return self.display.is_tv


def load():
    s = util.load_json(FILE, {})
    return s if isinstance(s, dict) else {}


def save(s):
    util.save_json(FILE, s)


# ---------------------------------------------------------------- kscreen & EDIDs (pure)
def mode_size(mode):
    s = (mode or {}).get("size") or {}
    return [int(s.get("width") or 0), int(s.get("height") or 0)]


def connected_outputs(kscreen, eds):
    """Every connected output (enabled OR disabled) from `kscreen-doctor -j` + sysfs EDIDs (pure)."""
    items = []
    for o in kscreen.get("outputs", []):
        if not o.get("connected", False):
            continue
        modes = o.get("modes") or []
        cur = next((m for m in modes if str(m.get("id")) == str(o.get("currentModeId"))), None)
        if cur is None:
            pref = {str(x) for x in (o.get("preferredModes") or [])}
            cur = next((m for m in modes if str(m.get("id")) in pref), None) or (modes[0] if modes else None)
        size = (cur or {}).get("size") or o.get("size") or {"width": 0, "height": 0}
        pw, ph = int(size.get("width") or 0), int(size.get("height") or 0)
        scale = float(o.get("scale") or 1.0)
        rot = int(o.get("rotation") or 1)
        lw, lh = (ph, pw) if rot in (2, 8, 32, 128) else (pw, ph)
        pos = o.get("pos") or {"x": 0, "y": 0}
        e = eds.get(o["name"], {})
        mm = o.get("sizeMM") or {}
        model = e.get("model", "")
        if model.startswith(o["name"] + "-"):
            model = model[len(o["name"]) + 1:]
        d = Display(
            connector=o["name"], x=float(pos.get("x") or 0), y=float(pos.get("y") or 0),
            w=(lw / scale) if scale else float(lw), h=(lh / scale) if scale else float(lh),
            scale=scale, px_w=pw, px_h=ph, hz=float((cur or {}).get("refreshRate") or 0),
            mm_w=int(mm.get("width") or e.get("mm_w") or 0), mm_h=int(mm.get("height") or e.get("mm_h") or 0),
            rotation=rot, internal=o["name"].startswith(INTERNAL) or o.get("type") == KSCREEN_PANEL,
            primary=o.get("priority") == 1, mirror=bool(o.get("replicationSource")),
            maker=e.get("maker", ""), model=model, serial=e.get("serial", ""), product=e.get("product", ""),
        )
        items.append(ConnectedOutput(
            display=d,
            enabled=bool(o.get("enabled")),
            priority=int(o.get("priority") or 0),
            current_mode_id=str(o.get("currentModeId") or ""),
            modes=modes,
            preferred_modes=[str(x) for x in (o.get("preferredModes") or [])],
        ))
    ds = [c.display for c in items]
    seen, twins = set(), set()
    for d in ds:
        key = f"{d.maker}-{d.product}"
        if not d.serial and d.maker:
            (twins if key in seen else seen).add(key)
    for d in ds:
        d.id = displays.identity(d, twins)
    displays.disambiguate_labels(ds)
    items.sort(key=lambda c: (not c.enabled, c.display.x, c.display.y, c.connector))
    return items


def find_tv(items, selector=None):
    """Pick the target TV from connected outputs: explicit `selector` (display id, connector, exact name/label,
    or unique case-insensitive substring), else auto-detected `is_tv` (preferring an enabled one). None if none."""
    if selector:
        sel = selector.strip()
        for c in items:
            if sel in (c.id, c.connector):
                return c
        low = sel.lower()
        for c in items:
            if low in (c.name.lower(), c.label.lower()):
                return c
        hits = [c for c in items if low in c.name.lower() or low in c.label.lower() or low in c.connector.lower()]
        return hits[0] if len(hits) == 1 else None
    tvs = [c for c in items if c.is_tv]
    if not tvs:
        return None
    return next((c for c in tvs if c.enabled), tvs[0])


def snapshot_output(c):
    """Serializable layout snapshot for one enabled output."""
    d = c.display
    return {
        "id": c.id,
        "connector": c.connector,
        "name": c.name,
        "pos": [round(d.x), round(d.y)],
        "scale": round(d.scale, 4),
        "rotation": d.rotation,
        "priority": c.priority,
        "mode": {"id": c.current_mode_id, "width": d.px_w, "height": d.px_h, "hz": round(d.hz, 3)},
    }


def match_live(entry, items, claimed=()):
    """Find the live ConnectedOutput for a saved entry: EDID id first, else connector if unclaimed."""
    eid = entry.get("id") or ""
    if eid:
        hit = next((c for c in items if c.id == eid and c.connector not in claimed), None)
        if hit:
            return hit
    conn = entry.get("connector") or ""
    if conn and conn not in claimed:
        hit = next((c for c in items if c.connector == conn), None)
        # Don't apply a saved monitor's layout onto a completely different monitor plugged into its old port
        if hit and (not eid or not hit.id or hit.id == eid or eid.startswith("conn:")):
            return hit
    return None


def match_mode(saved_mode, modes):
    """Best mode id in `modes` for `saved_mode` ({width, height, hz, id}), matching by size + closest Hz
    because mode ids can renumber when outputs reconnect. "" if none."""
    if not modes or not saved_mode:
        return ""
    want_w, want_h = int(saved_mode.get("width") or 0), int(saved_mode.get("height") or 0)
    want_hz = float(saved_mode.get("hz") or 0)
    if want_w and want_h:
        same = [m for m in modes if mode_size(m) == [want_w, want_h]]
        if same:
            if want_hz > 0:
                best = min(same, key=lambda m: abs(float(m.get("refreshRate") or 0) - want_hz))
                return str(best["id"])
            return str(same[0]["id"])
    sid = str(saved_mode.get("id") or "")
    if sid and any(str(m.get("id")) == sid for m in modes):
        return sid
    return ""


def preferred_mode_id(c):
    """Mode id to use when enabling a TV that was disabled (current mode, else preferred, else first)."""
    if c.current_mode_id and any(str(m.get("id")) == c.current_mode_id for m in c.modes):
        return c.current_mode_id
    for pid in c.preferred_modes:
        if any(str(m.get("id")) == pid for m in c.modes):
            return pid
    return str(c.modes[0]["id"]) if c.modes else ""


def build_focus_args(tv, others):
    """Atomic kscreen-doctor arguments to give the stage to `tv` and disable `others` (pure)."""
    args = []
    if not tv.enabled:
        args.append(f"output.{tv.connector}.enable")
        mid = preferred_mode_id(tv)
        if mid:
            args.append(f"output.{tv.connector}.mode.{mid}")
    args.append(f"output.{tv.connector}.priority.1")
    for o in others:
        args.append(f"output.{o.connector}.disable")
    return args


def build_restore_args(saved, items):
    """Atomic kscreen-doctor arguments to restore the saved topology across currently connected `items`,
    plus (conn_map, restored_connectors). Pure."""
    matched = []
    claimed = set()
    for entry in saved.get("outputs") or []:
        c = match_live(entry, items, claimed)
        if c:
            claimed.add(c.connector)
            matched.append((entry, c))

    conn_map = {c.id: c.connector for c in items if c.id}
    if not matched:
        return [], conn_map, []

    # Keep the layout anchored at 0,0 if a leftmost saved monitor is no longer connected
    min_x = min(int(e["pos"][0]) for e, _ in matched)
    min_y = min(int(e["pos"][1]) for e, _ in matched)

    args = []
    restored = []
    for entry, c in matched:
        conn = c.connector
        restored.append(conn)
        args.append(f"output.{conn}.enable")
        mid = match_mode(entry.get("mode"), c.modes)
        if mid:
            args.append(f"output.{conn}.mode.{mid}")
        px, py = int(entry["pos"][0]) - min_x, int(entry["pos"][1]) - min_y
        args.append(f"output.{conn}.position.{px},{py}")
        scale = float(entry.get("scale") or 1.0)
        args.append(f"output.{conn}.scale.{scale:g}")
        rot = ROTATIONS.get(int(entry.get("rotation") or 1), "none")
        args.append(f"output.{conn}.rotation.{rot}")
        prio = int(entry.get("priority") or 0)
        if 1 <= prio <= 100:
            args.append(f"output.{conn}.priority.{prio}")

    # If the TV was originally disabled, turn it back off — ONLY if at least one other output is being enabled
    tv_saved = saved.get("tv") or {}
    if tv_saved and not tv_saved.get("was_enabled", True):
        tv_live = match_live(tv_saved, items)
        if tv_live and tv_live.connector not in restored and restored:
            args.append(f"output.{tv_live.connector}.disable")

    return args, conn_map, restored


def sync_action(saved, items):
    """What `sync` should do while TV focus is on: 'noop', 'recover' (TV vanished while desk monitors stay
    disabled), or 'clear' (user manually re-enabled desk monitors, or nothing left to restore). Pure."""
    if not saved.get("on"):
        return "noop"
    tv_saved = saved.get("tv") or {}
    tv_live = match_live(tv_saved, items)
    tv_active = bool(tv_live and tv_live.enabled)

    disabled_ids = set(saved.get("disabled") or [])
    disabled_live = []
    for entry in saved.get("outputs") or []:
        if entry.get("id") in disabled_ids or (not disabled_ids and entry.get("connector") != tv_saved.get("connector")):
            c = match_live(entry, items)
            if c:
                disabled_live.append(c)

    any_still_off = any(not c.enabled for c in disabled_live)
    if not tv_active:
        return "recover" if any_still_off else "clear"
    if disabled_live and not any_still_off:
        return "clear"
    return "noop"


# ---------------------------------------------------------------- live system helpers
def read_kscreen():
    r = util.run("kscreen-doctor", "-j", quiet=True)
    try:
        return json.loads(r.stdout) if r.returncode == 0 else {}
    except ValueError:
        return {}


def probe_all():
    return connected_outputs(read_kscreen(), displays.edids())


def lit_keyboards():
    r = util.run(sys.executable, str(RGB), "status", quiet=True)
    try:
        return [d["id"] for d in json.loads(r.stdout)["devices"] if d["settings"].get("on")]
    except (ValueError, KeyError, TypeError):
        return []


def set_keyboards(ids, on):
    for dev in ids:
        util.run(sys.executable, str(RGB), "set", dev, "--on", "true" if on else "false")


def snapshot_windows(disable_conns, id_map, minimize=True):
    js = util.script("tv-focus-save", disable=list(disable_conns), minimize=bool(minimize), idMap=id_map)
    raw = kwinscript.run(js, answer=True, timeout=3.0)
    try:
        data = json.loads(raw)
        return data.get("windows") or [], data.get("active") or ""
    except ValueError:
        return [], ""


def wait_for_kwin_screens(want_conns, timeout=4.0):
    """Wait until KWin's workspace.screens includes every connector in `want_conns`."""
    want = set(want_conns)
    if not want:
        return True
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw = kwinscript.run("answer(JSON.stringify(workspace.screens.map(function(s){return String(s.name);})));",
                             answer=True, timeout=1.5)
        try:
            have = set(json.loads(raw))
        except ValueError:
            have = set()
        if want.issubset(have):
            return True
        time.sleep(0.15)
    return False


def restore_windows(windows, active, conn_map):
    if not windows:
        return 0
    js = util.script("tv-focus-restore", windows=windows, active=active or "", connMap=conn_map)
    raw = kwinscript.run(js, answer=True, timeout=3.0)
    try:
        return int(json.loads(raw).get("restored") or 0)
    except ValueError:
        return 0


def format_output(c):
    return {"id": c.id, "connector": c.connector, "name": c.name, "label": c.label,
            "enabled": c.enabled, "tv": c.is_tv}


def status_data(selector=None):
    saved = load()
    items = probe_all()
    cfg = (util.settings().get("tv_focus") or {})
    sel = selector or cfg.get("tv")
    tv = match_live(saved.get("tv") or {}, items) if saved.get("on") else find_tv(items, sel)
    others = [c for c in items if tv is None or c.connector != tv.connector]
    return {
        "on": bool(saved.get("on")),
        "available": tv is not None,
        "since": saved.get("since"),
        "tv": format_output(tv) if tv else saved.get("tv"),
        "others": [format_output(c) for c in others],
        "disabled": saved.get("disabled") or [] if saved.get("on") else [],
        "windows_saved": len(saved.get("windows") or []) if saved.get("on") else 0,
        "rgb_off": bool(saved.get("keyboards")) if saved.get("on") else False,
    }


# ---------------------------------------------------------------- on / off / sync
def turn_on(selector=None, keep_windows=False, dark_rgb=False):
    saved = load()
    if saved.get("on"):
        return status_data(selector)

    cfg = (util.settings().get("tv_focus") or {})
    sel = selector or cfg.get("tv")
    use_rgb = bool(dark_rgb or cfg.get("rgb"))

    items = probe_all()
    tv = find_tv(items, sel)
    if not tv:
        msg = f"no matching display for --tv {sel!r}" if sel else "no connected TV detected (use --tv <connector|id>)"
        util.log("tv-focus: %s", msg)
        print(msg, file=sys.stderr)
        sys.exit(2)

    others = [c for c in items if c.enabled and c.connector != tv.connector]
    if not others and tv.enabled:
        util.log("tv-focus: %s is already the only enabled display", tv.connector)
        return status_data(selector)

    enabled_before = [c for c in items if c.enabled]
    outputs_snap = [snapshot_output(c) for c in enabled_before]
    id_map = {c.connector: c.id for c in items if c.id}
    disable_conns = [c.connector for c in others]

    windows, active = snapshot_windows(disable_conns, id_map, minimize=not keep_windows)
    args = build_focus_args(tv, others)
    r = util.run("kscreen-doctor", *args)
    if r.returncode != 0:
        if windows and not keep_windows:
            restore_windows(windows, active, {c.id: c.connector for c in items if c.id})
        msg = f"kscreen-doctor failed: {(r.stderr or r.stdout).strip()}"
        util.warn("tv-focus: %s", msg)
        print(msg, file=sys.stderr)
        sys.exit(1)

    keyboards = lit_keyboards() if use_rgb else []
    if keyboards:
        set_keyboards(keyboards, False)

    save({
        "on": True,
        "since": int(time.time()),
        "tv": {"id": tv.id, "connector": tv.connector, "name": tv.name, "was_enabled": tv.enabled},
        "outputs": outputs_snap,
        "disabled": [c.id for c in others],
        "windows": windows,
        "active_window": active,
        "keyboards": keyboards,
    })
    util.log("tv-focus on: stage -> %s (%s), disabled %s, saved %d windows%s",
             tv.connector, tv.name, ", ".join(disable_conns) or "none", len(windows),
             f", rgb off: {', '.join(keyboards)}" if keyboards else "")
    return status_data(selector)


def turn_off(restore_wins=True, reason=""):
    saved = load()
    if not saved.get("on"):
        return status_data()

    items = probe_all()
    args, conn_map, restored = build_restore_args(saved, items)
    if args:
        r = util.run("kscreen-doctor", *args)
        if r.returncode != 0:
            msg = f"kscreen-doctor restore failed: {(r.stderr or r.stdout).strip()}"
            util.warn("tv-focus: %s", msg)
            print(msg, file=sys.stderr)
            sys.exit(1)

    restored_win_count = 0
    if restore_wins and saved.get("windows"):
        wait_for_kwin_screens(restored)
        time.sleep(0.25)        # brief settle for KWin workarea/struts before placing windows
        restored_win_count = restore_windows(saved["windows"], saved.get("active_window") or "", conn_map)

    keyboards = saved.get("keyboards") or []
    if keyboards:
        set_keyboards(keyboards, True)

    save({"on": False, "since": int(time.time())})
    util.log("tv-focus off%s: restored %s, %d windows%s",
             f" ({reason})" if reason else "", ", ".join(restored) or "none", restored_win_count,
             f", rgb on: {', '.join(keyboards)}" if keyboards else "")
    return status_data()


def sync():
    saved = load()
    if not saved.get("on"):
        return
    items = probe_all()
    action = sync_action(saved, items)
    if action == "recover":
        util.log("tv-focus sync: TV disconnected or disabled, restoring desk displays")
        turn_off(restore_wins=True, reason="tv-gone")
    elif action == "clear":
        keyboards = saved.get("keyboards") or []
        if keyboards:
            set_keyboards(keyboards, True)
        save({"on": False, "since": int(time.time())})
        util.log("tv-focus sync: displays restored externally, cleared state")


def parse_args(argv):
    cmd = None
    selector = None
    keep_windows = False
    no_windows = False
    dark_rgb = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(__doc__.strip())
            sys.exit(0)
        elif a == "--tv":
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                sys.exit("--tv takes a display id, connector name, or monitor name")
            selector = argv[i + 1]
            i += 2
            continue
        elif a == "--keep-windows":
            keep_windows = True
        elif a == "--no-windows":
            no_windows = True
        elif a == "--rgb":
            dark_rgb = True
        elif a.startswith("-"):
            sys.exit(f"unknown option: {a}\n\n{__doc__.strip()}")
        elif cmd is None:
            cmd = a
        else:
            sys.exit(f"unexpected argument: {a}\n\n{__doc__.strip()}")
        i += 1
    return cmd or "status", selector, keep_windows, no_windows, dark_rgb


def main(argv=None):
    cmd, selector, keep_windows, no_windows, dark_rgb = parse_args(sys.argv[1:] if argv is None else argv)
    if cmd == "status":
        print(json.dumps(status_data(selector), indent=2))
        return
    if cmd not in ("on", "off", "toggle", "sync"):
        sys.exit(__doc__.strip())
    util.hold_lock("tv-focus")
    if cmd == "sync":
        sync()
        return
    if cmd == "toggle":
        res = turn_off(restore_wins=not no_windows) if load().get("on") else turn_on(
            selector=selector, keep_windows=keep_windows, dark_rgb=dark_rgb)
    elif cmd == "on":
        res = turn_on(selector=selector, keep_windows=keep_windows, dark_rgb=dark_rgb)
    else:
        res = turn_off(restore_wins=not no_windows)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
