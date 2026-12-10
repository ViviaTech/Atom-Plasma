"""Deterministic KDE Plasma 6 Wayland + Atom Desktop automation primitives for the voice agent.

Replaces fragile ad-hoc bash/KWin scripting with fast, verified tools:
- window_control    list/focus/move/fullscreen/unfullscreen/maximize/minimize/close via KWin 6 scripting
- open_app_or_url   open URLs in Zen or launch desktop apps, optionally placing them onto a named screen
- youtube_search    structured YouTube search results (title, channel, duration, url) so the brain picks accurately
- desktop_input     persistent zero-delay Wayland uinput virtual keyboard/pointer (via system Python evdev)
- device_control    monitor brightness (PowerDevil + parallel ddcutil), keyboard RGB (bin/rgb.py), QuadCast LED,
                    and Atom's generic room.json lighting connector (zero hardcoded lamp drivers)
- capture_screen    Spectacle screenshot of active monitor, all monitors, or a named monitor cropped cleanly
"""
import base64
import colorsys
import concurrent.futures
import io
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config

log = logging.getLogger("atomvoice.desktop")

RICE = Path.home() / ".config/plasma-rice"
KWIN_RUN = RICE / "bin/kwin-run.py"
TV_FOCUS = RICE / "bin/tv-focus.py"
RGB_BIN = RICE / "bin/rgb.py"
DISPLAYS_FILE = Path.home() / ".local/state/rice/displays.json"
ROOM_FILE = Path.home() / ".config/atom-plasma/room.json"
SYS_PY = "/usr/bin/python3"

# ---------------------------------------------------------------- KWin script runner (via system Python dbus/GLib)
def _kwin(js, args=None, timeout=4.0):
    """Run one KWin JS snippet through Atom's kwin-run.py and parse its JSON answer."""
    prefix = f"var ARGS = {json.dumps(args if args is not None else {})};\n"
    r = subprocess.run(
        [SYS_PY, str(KWIN_RUN), "--answer", "--timeout", str(timeout)],
        input=prefix + js,
        capture_output=True, text=True, timeout=timeout + 4.0,
    )
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError((r.stderr or "KWin script returned no answer").strip())
    return json.loads(r.stdout.strip())


def _display_labels():
    """Map connector -> {label, name, is_tv} from displays.json + tv-focus status."""
    by_conn = {}
    try:
        if DISPLAYS_FILE.exists():
            data = json.loads(DISPLAYS_FILE.read_text(encoding="utf-8"))
            for info in data.values():
                if not isinstance(info, dict):
                    continue
                for c in info.get("connectors") or ():
                    if c not in by_conn:
                        by_conn[c] = {
                            "label": info.get("label") or c,
                            "name": info.get("name") or c,
                            "is_tv": "tv" in str(info.get("label") or "").lower()
                                     or "tv" in str(info.get("name") or "").lower(),
                        }
    except (OSError, ValueError):
        pass
    try:
        r = subprocess.run([SYS_PY, str(TV_FOCUS), "status"], capture_output=True, text=True, timeout=4)
        if r.returncode == 0 and r.stdout.strip():
            st = json.loads(r.stdout)
            tv = st.get("tv") or {}
            if tv.get("connector"):
                by_conn[tv["connector"]] = {
                    "label": tv.get("label") or "TV",
                    "name": tv.get("name") or "TV",
                    "is_tv": True,
                }
            for o in st.get("others") or ():
                if o.get("connector"):
                    by_conn[o["connector"]] = {
                        "label": o.get("label") or o["connector"],
                        "name": o.get("name") or o["connector"],
                        "is_tv": False,
                    }
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return by_conn


_KWIN_LIST_JS = r"""
function isUserWindow(w) {
    if (!w || !w.normalWindow || w.specialWindow || w.desktopWindow || w.dock) return false;
    var cls = String(w.resourceClass || "");
    return cls !== "plasmashell" && cls !== "kwin_wayland" && cls !== "ksmserver";
}
var screens = [];
var ss = workspace.screens || [];
for (var i = 0; i < ss.length; i++) {
    var s = ss[i];
    var g = s.geometry;
    screens.push({
        name: String(s.name),
        x: Math.round(g.x), y: Math.round(g.y),
        width: Math.round(g.width), height: Math.round(g.height),
        scale: Number(s.devicePixelRatio || 1)
    });
}
var activeId = workspace.activeWindow ? String(workspace.activeWindow.internalId) : "";
var wins = typeof workspace.windowList === "function" ? workspace.windowList() : workspace.stackingOrder;
var out = [];
for (var j = 0; j < wins.length; j++) {
    var w = wins[j];
    if (!isUserWindow(w)) continue;
    var fg = w.frameGeometry;
    out.push({
        id: String(w.internalId),
        app: String(w.resourceClass || ""),
        title: String(w.caption || ""),
        screen: w.output ? String(w.output.name) : "",
        active: String(w.internalId) === activeId,
        fullscreen: !!w.fullScreen,
        maximized: Number(w.maximizeMode || 0) !== 0,
        minimized: !!w.minimized,
        x: fg ? Math.round(fg.x) : 0,
        y: fg ? Math.round(fg.y) : 0,
        w: fg ? Math.round(fg.width) : 0,
        h: fg ? Math.round(fg.height) : 0
    });
}
answer(JSON.stringify({screens: screens, windows: out}));
"""


def _primary_screen():
    """The connector KDE calls primary (priority 1), or ""."""
    try:
        r = subprocess.run(["kscreen-doctor", "-j"], capture_output=True, text=True, timeout=4)
        return next((o["name"] for o in json.loads(r.stdout)["outputs"]
                     if o.get("enabled") and o.get("priority") == 1), "")
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return ""


def _enrich_screens(screens):
    labels = _display_labels()
    primary = _primary_screen()
    for s in screens:
        meta = labels.get(s["name"], {})
        s["label"] = meta.get("label") or s["name"]
        s["model"] = meta.get("name") or s["name"]
        s["is_tv"] = bool(meta.get("is_tv")) or ("tv" in s["label"].lower())
        s["is_laptop"] = s["name"].startswith("eDP") or "laptop" in s["label"].lower()
    # Annotate spatial roles (left, main/center, right) among non-TV screens
    desk = sorted([s for s in screens if not s["is_tv"]], key=lambda s: s["x"])
    for s in screens:
        roles = []
        if s["is_tv"]:
            roles.append("tv")
        if s["is_laptop"]:
            roles.append("laptop")
        if s["name"] == primary:
            roles.append("main")
        if desk and s is desk[0] and len(desk) >= 2:
            roles.append("left")
        if desk and s is desk[-1] and len(desk) >= 2:
            roles.append("right")
        s["roles"] = roles
    return screens


def resolve_screen(screens, query):
    """Match a natural monitor reference ('tv', 'main', 'left', 'laptop', '4k', '1440p', 'HDMI-A-1') to a screen."""
    q = (query or "").strip().lower()
    if not q or not screens:
        return None
    for s in screens:
        if s["name"].lower() == q:
            return s
    aliases = {
        "television": "tv", "tele": "tv", "televisao": "tv", "televisão": "tv", "xiaomi": "tv",
        "primary": "main", "principal": "main", "center": "main", "middle": "main", "centro": "main",
        "izquierda": "left", "esquerda": "left", "derecho": "right", "derecha": "right", "direita": "right",
        "portatil": "laptop", "portátil": "laptop", "notebook": "laptop", "internal": "laptop",
    }
    norm = aliases.get(q, q)
    for s in screens:
        if norm in s.get("roles", ()):
            return s
    for s in screens:
        hay = f"{s.get('label', '')} {s.get('model', '')} {s['name']}".lower()
        if norm in hay or q in hay:
            return s
    if norm == "main":
        non_tv = [s for s in screens if not s.get("is_tv") and not s.get("is_laptop")]
        return non_tv[0] if non_tv else screens[0]
    if norm == "tv" and len(screens) == 1:
        return screens[0]
    return None


_KWIN_ACT_JS = r"""
function isUserWindow(w) {
    if (!w || !w.normalWindow || w.specialWindow || w.desktopWindow || w.dock) return false;
    var cls = String(w.resourceClass || "");
    return cls !== "plasmashell" && cls !== "kwin_wayland" && cls !== "ksmserver";
}
var wins = typeof workspace.windowList === "function" ? workspace.windowList() : workspace.stackingOrder;
var target = null;
var match = String(ARGS.match || "").toLowerCase();
var wid = String(ARGS.window_id || "");
var candidates = [];
for (var i = 0; i < wins.length; i++) {
    var w = wins[i];
    if (!isUserWindow(w)) continue;
    if (wid && String(w.internalId) === wid) { target = w; break; }
    if (!wid && match) {
        var hay = (String(w.resourceClass || "") + " " + String(w.caption || "")).toLowerCase();
        if (hay.indexOf(match) >= 0) candidates.push(w);
    }
}
if (!target && candidates.length > 0) {
    // Prefer active, then non-minimized, then newest (highest stacking order)
    var activeId = workspace.activeWindow ? String(workspace.activeWindow.internalId) : "";
    for (var k = candidates.length - 1; k >= 0; k--) {
        if (String(candidates[k].internalId) === activeId) { target = candidates[k]; break; }
    }
    if (!target) {
        for (var k = candidates.length - 1; k >= 0; k--) {
            if (!candidates[k].minimized) { target = candidates[k]; break; }
        }
    }
    if (!target) target = candidates[candidates.length - 1];
}
if (!target && !wid && !match && workspace.activeWindow && isUserWindow(workspace.activeWindow)) {
    target = workspace.activeWindow;
}
if (!target) {
    answer(JSON.stringify({ok: false, error: "no matching window found"}));
} else {
    var act = String(ARGS.action || "");
    var err = "";
    try {
        if (act === "focus") {
            if (target.minimized) target.minimized = false;
            workspace.activeWindow = target;
        } else if (act === "move") {
            var scr = null;
            for (var s = 0; s < workspace.screens.length; s++) {
                if (String(workspace.screens[s].name) === String(ARGS.screen)) { scr = workspace.screens[s]; break; }
            }
            if (!scr) {
                err = "screen not active: " + String(ARGS.screen);
            } else {
                if (target.minimized) target.minimized = false;
                var wasFs = !!target.fullScreen;
                if (wasFs) target.fullScreen = false;
                if (target.maximizeMode) target.setMaximize(false, false);
                workspace.sendClientToScreen(target, scr);
                if (ARGS.maximize !== false) target.setMaximize(true, true);
                if (wasFs && ARGS.keep_fullscreen) target.fullScreen = true;
                workspace.activeWindow = target;
            }
        } else if (act === "fullscreen") {
            if (target.minimized) target.minimized = false;
            workspace.activeWindow = target;
            target.fullScreen = true;
        } else if (act === "unfullscreen") {
            target.fullScreen = false;
        } else if (act === "maximize") {
            if (target.minimized) target.minimized = false;
            if (target.fullScreen) target.fullScreen = false;
            target.setMaximize(true, true);
            workspace.activeWindow = target;
        } else if (act === "minimize") {
            target.minimized = true;
        } else if (act === "close") {
            target.closeWindow();
        } else {
            err = "unknown action: " + act;
        }
    } catch (e) {
        err = String(e);
    }
    answer(JSON.stringify({
        ok: !err,
        error: err,
        window: {
            id: String(target.internalId),
            app: String(target.resourceClass || ""),
            title: String(target.caption || ""),
            screen: target.output ? String(target.output.name) : "",
            fullscreen: !!target.fullScreen,
            maximized: Number(target.maximizeMode || 0) !== 0,
            minimized: !!target.minimized
        }
    }));
}
"""


def window_control(action, match="", window_id="", screen=""):
    """Inspect or control live desktop windows cleanly via KWin 6."""
    data = _kwin(_KWIN_LIST_JS)
    screens = _enrich_screens(data.get("screens") or [])
    by_conn = {s["name"]: s["label"] for s in screens}
    if action == "list":
        for w in data.get("windows") or []:
            w["screen_label"] = by_conn.get(w["screen"], w["screen"])
        return json.dumps({"screens": screens, "windows": data.get("windows") or []}, ensure_ascii=False)
    target_conn = ""
    if action == "move":
        scr = resolve_screen(screens, screen)
        if not scr:
            avail = ", ".join(f"{s['label']} ({s['name']})" for s in screens)
            return json.dumps({"ok": False, "error": f"screen {screen!r} not active; active screens: {avail}"})
        target_conn = scr["name"]
    res = _kwin(_KWIN_ACT_JS, {"action": action, "match": match, "window_id": window_id,
                               "screen": target_conn, "maximize": True})
    if res.get("window"):
        sc = res["window"].get("screen", "")
        res["window"]["screen_label"] = by_conn.get(sc, sc)
    return json.dumps(res, ensure_ascii=False)


# ---------------------------------------------------------------- App & URL launching
_APP_ALIASES = {
    "zen": str(Path.home() / ".local/bin/zen"),
    "zen browser": str(Path.home() / ".local/bin/zen"),
    "browser": str(Path.home() / ".local/bin/zen"),
    "firefox": "firefox",
    "terminal": "konsole",
    "konsole": "konsole",
    "files": "dolphin",
    "dolphin": "dolphin",
    "settings": str(RICE / "bin/systemsettings"),
    "system settings": str(RICE / "bin/systemsettings"),
    "spotify": "spotify",
    "discord": "discord",
    "steam": "steam",
    "obs": "obs",
    "code": "code",
    "vscode": "code",
}


def _find_desktop_exec(name):
    q = name.strip().lower()
    for base in (Path.home() / ".local/share/applications", Path("/usr/share/applications")):
        if not base.is_dir():
            continue
        for p in base.glob("*.desktop"):
            try:
                txt = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            nm = re.search(r"^Name=(.+)$", txt, re.M)
            ex = re.search(r"^Exec=(.+)$", txt, re.M)
            if nm and ex and (q == nm.group(1).strip().lower() or q in p.stem.lower()):
                parts = [tok for tok in ex.group(1).strip().split() if not tok.startswith("%")]
                if parts:
                    return parts
    return None


def _looks_like_url(target):
    t = target.strip()
    if re.match(r"^https?://", t, re.I):
        return t
    if " " not in t and re.match(r"^[a-z0-9.-]+\.[a-z]{2,}(/.*)?$", t, re.I):
        return "https://" + t
    return None


def open_app_or_url(target, screen="", new_window=False):
    """Open a URL in Zen (or launch an app) and optionally place and focus its window on `screen`."""
    target = (target or "").strip()
    if not target:
        raise ValueError("target is required")
    before = _kwin(_KWIN_LIST_JS)
    before_ids = {w["id"] for w in before.get("windows") or []}
    screens = _enrich_screens(before.get("screens") or [])
    dest = resolve_screen(screens, screen) if screen else None

    url = _looks_like_url(target)
    if url:
        zen = Path.home() / ".local/bin/zen"
        if zen.exists():
            flag = "--new-window" if (new_window or dest) else "--new-tab"
            cmd = [str(zen), flag, url]
            match_hint = "zen"
        else:
            cmd = ["xdg-open", url]
            match_hint = ""
    else:
        key = target.lower()
        exe = _APP_ALIASES.get(key)
        if exe and (Path(exe).exists() or shutil.which(exe)):
            cmd = [exe]
        else:                       # (only apps: this tool runs unasked, so never a bare command like "reboot")
            cmd = _find_desktop_exec(target)
        if not cmd:
            return json.dumps({"ok": False, "error": f"could not find app {target!r}"})
        match_hint = Path(cmd[0]).name.lower()

    launch = (["systemd-run", "--user", "--scope", "--quiet", "--"] + cmd) if shutil.which("systemd-run") else cmd
    subprocess.Popen(launch, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL, start_new_session=True)

    # Wait briefly for a new window (up to 4.5s) and place it on `dest` if requested
    new_win = None
    deadline = time.monotonic() + (4.5 if (dest or url or new_window) else 1.5)
    while time.monotonic() < deadline:
        time.sleep(0.35)
        try:
            cur = _kwin(_KWIN_LIST_JS)
        except Exception:
            continue
        for w in reversed(cur.get("windows") or []):
            if w["id"] not in before_ids:
                new_win = w
                break
        if new_win:
            break

    if dest:
        if new_win:
            return window_control("move", window_id=new_win["id"], screen=dest["name"])
        if match_hint:
            return window_control("move", match=match_hint, screen=dest["name"])
    return json.dumps({"ok": True, "launched": cmd, "window": new_win}, ensure_ascii=False)


# ---------------------------------------------------------------- Structured YouTube search
def youtube_search(query, limit=6):
    """Fetch top YouTube search results with title, channel, duration and watch URL."""
    q = (query or "").strip()
    if not q:
        raise ValueError("query is required")
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q)
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:136.0) Gecko/20100101 Firefox/136.0",
        "Accept-Language": "en-US,en;q=0.9",
        "Cookie": "CONSENT=YES+cb.20240101-01-p0.en+FX+999",
    })
    with urllib.request.urlopen(req, timeout=12) as r:
        html = r.read().decode("utf-8", errors="ignore")
    marker = "var ytInitialData = "
    idx = html.find(marker)
    if idx < 0:
        marker = "ytInitialData = "
        idx = html.find(marker)
    if idx < 0:
        return json.dumps({"ok": False, "error": "could not parse YouTube search page"})
    j = html.find("{", idx)
    data, _ = json.JSONDecoder().raw_decode(html, j)

    results = []
    def walk(obj):
        if len(results) >= limit:
            return
        if isinstance(obj, dict):
            vr = obj.get("videoRenderer")
            if isinstance(vr, dict) and vr.get("videoId"):
                vid = vr["videoId"]
                title_runs = (vr.get("title") or {}).get("runs") or []
                title = "".join(r.get("text", "") for r in title_runs)
                ch_runs = (vr.get("ownerText") or vr.get("longBylineText") or {}).get("runs") or []
                channel = "".join(r.get("text", "") for r in ch_runs)
                dur = (vr.get("lengthText") or {}).get("simpleText", "")
                views = (vr.get("shortViewCountText") or {}).get("simpleText", "")
                results.append({
                    "index": len(results) + 1,
                    "title": title,
                    "channel": channel,
                    "duration": dur,
                    "views": views,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "video_id": vid,
                })
                return
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(data)
    return json.dumps({"ok": True, "query": q, "results": results}, ensure_ascii=False)


# ---------------------------------------------------------------- Persistent zero-delay Wayland uinput helper
_UINPUT_WORKER = r'''
import json, sys, time
from evdev import UInput, ecodes as e

class FastUInput(UInput):
    def _find_device(self, fd):
        return None

SPECIAL = {
    "enter": e.KEY_ENTER, "return": e.KEY_ENTER, "esc": e.KEY_ESC, "escape": e.KEY_ESC,
    "space": e.KEY_SPACE, "tab": e.KEY_TAB, "backspace": e.KEY_BACKSPACE, "delete": e.KEY_DELETE,
    "up": e.KEY_UP, "down": e.KEY_DOWN, "left": e.KEY_LEFT, "right": e.KEY_RIGHT,
    "home": e.KEY_HOME, "end": e.KEY_END, "pageup": e.KEY_PAGEUP, "pagedown": e.KEY_PAGEDOWN,
    "ctrl": e.KEY_LEFTCTRL, "control": e.KEY_LEFTCTRL, "alt": e.KEY_LEFTALT,
    "shift": e.KEY_LEFTSHIFT, "super": e.KEY_LEFTMETA, "meta": e.KEY_LEFTMETA,
    "f1": e.KEY_F1, "f2": e.KEY_F2, "f3": e.KEY_F3, "f4": e.KEY_F4, "f5": e.KEY_F5, "f6": e.KEY_F6,
    "f7": e.KEY_F7, "f8": e.KEY_F8, "f9": e.KEY_F9, "f10": e.KEY_F10, "f11": e.KEY_F11, "f12": e.KEY_F12,
    "volumeup": e.KEY_VOLUMEUP, "volumedown": e.KEY_VOLUMEDOWN, "mute": e.KEY_MUTE,
    "playpause": e.KEY_PLAYPAUSE, "next": e.KEY_NEXTSONG, "previous": e.KEY_PREVIOUSSONG,
    "-": e.KEY_MINUS, "=": e.KEY_EQUAL, "[": e.KEY_LEFTBRACE, "]": e.KEY_RIGHTBRACE,
    ";": e.KEY_SEMICOLON, "'": e.KEY_APOSTROPHE, ",": e.KEY_COMMA, ".": e.KEY_DOT, "/": e.KEY_SLASH,
    "\\": e.KEY_BACKSLASH, "`": e.KEY_GRAVE, " ": e.KEY_SPACE,
}
SHIFTED = {
    "!": e.KEY_1, "@": e.KEY_2, "#": e.KEY_3, "$": e.KEY_4, "%": e.KEY_5, "^": e.KEY_6,
    "&": e.KEY_7, "*": e.KEY_8, "(": e.KEY_9, ")": e.KEY_0, "_": e.KEY_MINUS, "+": e.KEY_EQUAL,
    "{": e.KEY_LEFTBRACE, "}": e.KEY_RIGHTBRACE, ":": e.KEY_SEMICOLON, '"': e.KEY_APOSTROPHE,
    "<": e.KEY_COMMA, ">": e.KEY_DOT, "?": e.KEY_SLASH, "|": e.KEY_BACKSLASH, "~": e.KEY_GRAVE,
}

def keycode(tok):
    t = tok.strip().lower()
    if t in SPECIAL:
        return SPECIAL[t]
    if len(t) == 1 and t.isalnum():
        return getattr(e, f"KEY_{t.upper()}", None)
    return getattr(e, f"KEY_{t.upper()}", None)

all_keys = sorted(set(SPECIAL.values()) | set(SHIFTED.values()) |
                  {getattr(e, f"KEY_{c}") for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"})
ui = FastUInput({e.EV_KEY: all_keys}, name="atom-voice-kbd")
time.sleep(0.35)
sys.stdout.write('{"ready":true}\n'); sys.stdout.flush()

def tap_combo(spec):
    parts = [p for p in spec.split("+") if p.strip()]
    codes = [keycode(p) for p in parts]
    if not codes or any(c is None for c in codes):
        return f"unknown key in {spec!r}"
    for c in codes:
        ui.write(e.EV_KEY, c, 1)
    ui.syn()
    time.sleep(0.03)
    for c in reversed(codes):
        ui.write(e.EV_KEY, c, 0)
    ui.syn()
    return None

def type_text(s):
    for ch in s:
        if ch in SHIFTED:
            ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
            ui.write(e.EV_KEY, SHIFTED[ch], 1); ui.syn()
            time.sleep(0.015)
            ui.write(e.EV_KEY, SHIFTED[ch], 0)
            ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0); ui.syn()
        elif "A" <= ch <= "Z":
            c = getattr(e, f"KEY_{ch}")
            ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
            ui.write(e.EV_KEY, c, 1); ui.syn()
            time.sleep(0.015)
            ui.write(e.EV_KEY, c, 0)
            ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0); ui.syn()
        else:
            c = keycode(ch)
            if c is None:
                continue
            ui.write(e.EV_KEY, c, 1); ui.syn()
            time.sleep(0.015)
            ui.write(e.EV_KEY, c, 0); ui.syn()
        time.sleep(0.015)

for line in sys.stdin:
    try:
        req = json.loads(line)
        act = req.get("action")
        if act == "key":
            err = None
            for step in str(req.get("keys") or "").split():
                err = tap_combo(step)
                if err:
                    break
                time.sleep(0.05)
            out = {"ok": not err, "error": err or ""}
        elif act == "type":
            type_text(str(req.get("text") or ""))
            out = {"ok": True}
        else:
            out = {"ok": False, "error": f"unknown input action {act!r}"}
    except Exception as ex:
        out = {"ok": False, "error": str(ex)}
    sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()
'''


class _InputHelper:
    def __init__(self):
        self._lock = threading.Lock()
        self._proc = None

    def _ensure(self):
        if self._proc and self._proc.poll() is None:
            return self._proc
        proc = subprocess.Popen(
            [SYS_PY, "-u", "-c", _UINPUT_WORKER],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1, start_new_session=True,
        )
        ready = proc.stdout.readline()
        if not ready or '"ready":true' not in ready:
            err = proc.stderr.read() if proc.stderr else ""
            proc.terminate()
            raise RuntimeError(f"uinput helper failed: {err.strip() or 'no ready signal'}")
        self._proc = proc
        return proc

    def send(self, req):
        with self._lock:
            p = self._ensure()
            p.stdin.write(json.dumps(req) + "\n")
            p.stdin.flush()
            line = p.stdout.readline()
            if not line:
                self._proc = None
                raise RuntimeError("uinput helper closed unexpectedly")
            return json.loads(line)


_INPUT = _InputHelper()


TERMINALS = ("konsole", "yakuake", "alacritty", "kitty", "wezterm", "ghostty", "foot", "xterm")


def _in_terminal():
    try:
        return any(w["active"] and any(t in w["app"].lower() for t in TERMINALS)
                   for w in _kwin(_KWIN_LIST_JS).get("windows") or [])
    except Exception:
        return True                 # (can't tell where the keys would land: don't send them)


def desktop_input(action, keys="", text=""):
    """Send key presses ('f', 'k', 'space', 'ctrl+w', 'ctrl+l return') or type text into the focused window."""
    if _in_terminal():              # (typing a command there would slip past Claude Code's permission rules)
        return json.dumps({"ok": False, "error": "a terminal has the focus (or can't be ruled out): "
                                                 "run commands with Bash instead"})
    if action == "type" and text and not text.isascii() and shutil.which("wl-copy"):
        subprocess.run(["wl-copy", "--", text], timeout=3, check=False)
        res = _INPUT.send({"action": "key", "keys": "ctrl+v"})
        return json.dumps(res)
    res = _INPUT.send({"action": action, "keys": keys, "text": text})
    return json.dumps(res)


# ---------------------------------------------------------------- Device controls (brightness, RGB, mic LED, Room)
def _set_laptop_brightness(pct):
    r_max = subprocess.run(
        ["qdbus6", "org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/Actions/BrightnessControl",
         "org.kde.Solid.PowerManagement.Actions.BrightnessControl.brightnessMax"],
        capture_output=True, text=True, timeout=4,
    )
    if r_max.returncode != 0 or not r_max.stdout.strip().isdigit():
        return "laptop: unavailable"
    mx = int(r_max.stdout.strip())
    val = int(round(mx * max(0, min(100, pct)) / 100.0))
    r = subprocess.run(
        ["qdbus6", "org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/Actions/BrightnessControl",
         "org.kde.Solid.PowerManagement.Actions.BrightnessControl.setBrightness", str(val)],
        capture_output=True, text=True, timeout=4,
    )
    return f"laptop: {pct}%" if r.returncode == 0 else f"laptop failed: {r.stderr.strip()}"


def _detect_ddc_displays():
    if not shutil.which("ddcutil"):
        return []
    r = subprocess.run(["ddcutil", "detect", "--brief"], capture_output=True, text=True, timeout=8)
    ids = re.findall(r"^Display\s+(\d+)", r.stdout, re.M)
    return [int(i) for i in ids]


def _set_ddc(display_num, pct):
    r = subprocess.run(["ddcutil", "--display", str(display_num), "setvcp", "10", str(max(0, min(100, pct)))],
                       capture_output=True, text=True, timeout=10)
    return f"display {display_num}: {pct}%" if r.returncode == 0 else f"display {display_num} failed"


def _brightness_control(action, value, device):
    if action == "status":
        r = subprocess.run(
            ["qdbus6", "org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/Actions/BrightnessControl",
             "org.kde.Solid.PowerManagement.Actions.BrightnessControl.brightness"],
            capture_output=True, text=True, timeout=4,
        )
        return json.dumps({"ok": True, "laptop_raw": r.stdout.strip()})
    v = str(value or "").strip().lower()
    if v in ("min", "minimum", "lowest", "off"):
        pct = 0
    elif v in ("max", "maximum", "full"):
        pct = 100
    elif v in ("dim", "low"):
        pct = 20
    elif v in ("medium", "half"):
        pct = 50
    else:
        m = re.search(r"-?\d+", v)
        if not m:
            return json.dumps({"ok": False, "error": f"expected brightness percentage 0..100, got {value!r}"})
        pct = max(0, min(100, int(m.group())))
    dev = (device or "all").strip().lower()
    results = []
    if dev in ("all", "laptop", "internal"):
        results.append(_set_laptop_brightness(pct))
    if dev != "laptop" and shutil.which("ddcutil"):
        displays = _detect_ddc_displays()
        if dev.isdigit():
            displays = [int(dev)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(displays))) as ex:
            results.extend(ex.map(lambda d: _set_ddc(d, pct), displays))
    return json.dumps({"ok": True, "brightness": pct, "results": results})


def _keyboard_lights(action, value, device):
    dev = (device or "all").strip().lower()
    if dev not in ("all", "laptop", "razer"):
        dev = "razer" if "razer" in dev or "external" in dev else "laptop" if "lap" in dev else "all"
    if action == "status":
        r = subprocess.run([SYS_PY, str(RGB_BIN), "status"], capture_output=True, text=True, timeout=8)
        return r.stdout.strip() or r.stderr.strip()
    cmd = [SYS_PY, str(RGB_BIN), "set", dev]
    if action == "off":
        cmd += ["--on", "false"]
    elif action == "on":
        cmd += ["--on", "true"]
    elif action == "auto":
        cmd += ["--mode", "auto", "--on", "true"]
    elif action == "set":
        v = str(value or "").strip()
        if v.startswith("#") and len(v) == 7:
            cmd += ["--mode", "manual", "--colour", v, "--on", "true"]
        elif v.isdigit():
            cmd += ["--brightness", str(max(0, min(100, int(v)))), "--on", "true"]
        elif v.lower() in ("off", "false", "0"):
            cmd += ["--on", "false"]
        else:
            cmd += ["--on", "true"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    return json.dumps({"ok": r.returncode == 0, "device": dev, "out": (r.stdout + r.stderr).strip()[:500]})


def _hub_light(light_id):
    """(base URL, header) of the room.json hub driver that answers for extra light `light_id` (its `lights`
    list, room_hub_v1), or None."""
    try:
        drivers = json.loads(ROOM_FILE.read_text(encoding="utf-8")).get("drivers") or []
    except (OSError, ValueError):
        return None
    for d in drivers:
        if not isinstance(d, dict) or not d.get("baseUrl") or d.get("enabled") is False:
            continue
        if not (d.get("kind") == "hub" or d.get("protocol") == "room_hub_v1"):
            continue
        if any(isinstance(l, dict) and l.get("id") == light_id and l.get("enabled") is not False
               for l in d.get("lights") or []):
            return str(d["baseUrl"]).rstrip("/"), str(d.get("header") or "X-Atom-Room")
    return None


def _mic_light_hub(hub, action, value):
    """The mic light through the room hub (the service that keeps its daemon): off, on, dim, N %, #rrggbb."""
    base, header = hub
    v = str(value or "").strip().lower()
    if action == "status":
        with urllib.request.urlopen(base + "/api/state", timeout=8) as resp:
            return json.dumps({"ok": True, "state": (json.loads(resp.read().decode()).get("lights") or {}).get("mic")})
    if action == "off" or v in ("0", "off", "false"):
        body = {"on": False}
    elif action == "dim" or v == "dim":
        body = {"bright": 5}
    elif re.fullmatch(r"#?[0-9a-f]{6}", v):
        body = {"color": "#" + v.lstrip("#")}
    elif v.rstrip("%").isdigit():
        body = {"bright": max(1, min(100, int(v.rstrip("%"))))}
    else:
        body = {"on": True}
    req = urllib.request.Request(base + "/api/lights/mic", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", header: "1"})
    try:
        with urllib.request.urlopen(req, timeout=9) as resp:
            st = (json.loads(resp.read().decode()).get("lights") or {}).get("mic") or {}
    except urllib.error.HTTPError as e:
        with e:
            return json.dumps({"ok": False, "error": f"HTTP {e.code}: {e.read().decode(errors='replace')[:200]}"})
    return json.dumps({"ok": True, "state": {k: st.get(k) for k in ("on", "mode", "color", "bright", "status")}})


def _mic_light(action, value):
    hub = _hub_light("mic")
    if hub:     # the room service owns the light (a second quadcastrgb can't open it)
        try:
            return _mic_light_hub(hub, action, value)
        except (OSError, ValueError) as e:
            return json.dumps({"ok": False, "error": f"the room service didn't answer: {e}"})
    if not shutil.which("quadcastrgb"):
        return json.dumps({"ok": False, "error": "quadcastrgb is not installed"})
    if action == "off" or str(value).strip().lower() in ("0", "off", "false"):
        subprocess.run(["systemctl", "--user", "stop", "quadcast-dim.service"], capture_output=True, timeout=5)
        r = subprocess.run(["systemd-run", "--user", "-p", "Type=forking", "/usr/bin/quadcastrgb", "solid", "0"],
                           capture_output=True, text=True, timeout=8)
        return json.dumps({"ok": r.returncode == 0, "state": "off"})
    if action == "dim" or str(value).strip().lower() == "dim":
        r = subprocess.run(["systemctl", "--user", "restart", "quadcast-dim.service"],
                           capture_output=True, text=True, timeout=8)
        if r.returncode != 0:
            subprocess.run(["systemd-run", "--user", "-p", "Type=forking", "/usr/bin/quadcastrgb", "solid", "5"],
                           capture_output=True, timeout=8)
        return json.dumps({"ok": True, "state": "dim"})
    color = re.sub(r"[^0-9a-fA-F]", "", str(value or "")) or "ffffff"
    subprocess.run(["systemctl", "--user", "stop", "quadcast-dim.service"], capture_output=True, timeout=5)
    r = subprocess.run(["systemd-run", "--user", "-p", "Type=forking", "/usr/bin/quadcastrgb", "solid", color],
                       capture_output=True, text=True, timeout=8)
    return json.dumps({"ok": r.returncode == 0, "state": color})


def _room_requests(driver, action, value):
    """(path, body) for one driver, as modules/README.md defines the protocols (RoomLight.qml speaks the same)."""
    hub = driver.get("kind") == "hub" or driver.get("protocol") == "room_hub_v1"
    v = str(value or "").strip().lower()
    if action in ("on", "off"):
        return ("/api/strip", {"on": action == "on"}) if hub else ("/set", {"power": action})
    if action == "dim" and not v:
        v = "20"
    num = v.rstrip("%")
    if num.isdigit():
        level = max(1, min(100, int(num)))
        return ("/api/strip", {"bright": level, "on": True}) if hub else ("/set", {"bright": level})
    if re.fullmatch(r"#[0-9a-f]{6}", v):
        if hub:
            return "/api/strip", {"color": v, "on": True}
        h, s, _ = colorsys.rgb_to_hsv(*(int(v[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        return "/set", {"hsv": [round(h * 360), round(s * 100)]}
    if v and not hub:
        return "/set", {"scene": v}
    return None


def _room_control(action, value, device):
    """Generic Atom Room connector (~/.config/atom-plasma/room.json); ships zero hardware drivers."""
    try:
        drivers = json.loads(ROOM_FILE.read_text(encoding="utf-8")).get("drivers") or []
    except FileNotFoundError:
        drivers = []
    except (OSError, ValueError) as e:
        return json.dumps({"ok": False, "error": f"invalid room.json: {e}"})
    drivers = [d for d in drivers if isinstance(d, dict) and d.get("baseUrl") and d.get("enabled") is not False]
    if not drivers:
        return json.dumps({"ok": False, "error": "no room lighting drivers configured"})
    want = (device or "").strip().lower()
    chosen = [d for d in drivers if not want or want == "all"
              or want in str(d.get("label", "")).lower() or want in str(d.get("kind", "")).lower()]
    out = []
    for d in chosen or drivers:
        base = str(d["baseUrl"]).rstrip("/")
        hub = d.get("kind") == "hub" or d.get("protocol") == "room_hub_v1"
        name = d.get("label") or d.get("kind")
        try:
            if action == "status":
                with urllib.request.urlopen(base + ("/api/state" if hub else "/state"), timeout=8) as resp:
                    out.append({"driver": name, "state": json.loads(resp.read().decode())})
                continue
            job = _room_requests(d, action, value)
            if not job:
                out.append({"driver": name, "ok": False, "error": f"can't do {action} {value!r} on this one"})
                continue
            req = urllib.request.Request(base + job[0], data=json.dumps(job[1]).encode(), method="POST",
                                         headers={"Content-Type": "application/json",
                                                  str(d.get("header") or "X-Atom-Room"): "1"})
            with urllib.request.urlopen(req, timeout=9) as resp:
                out.append({"driver": name, "ok": True, "status": resp.status})
        except Exception as e:
            out.append({"driver": name, "ok": False, "error": str(e)})
    return json.dumps({"ok": all(o.get("ok", True) for o in out), "drivers": out}, ensure_ascii=False)


def device_control(target, action, value="", device=""):
    t = (target or "").strip().lower()
    a = (action or "").strip().lower()
    if t == "brightness":
        return _brightness_control(a, value, device)
    if t in ("keyboard_lights", "keyboard", "rgb"):
        return _keyboard_lights(a, value, device)
    if t in ("mic_light", "mic", "quadcast"):
        return _mic_light(a, value)
    if t == "room":
        return _room_control(a, value, device)
    raise ValueError(f"unknown device target {target!r}; use brightness, keyboard_lights, mic_light, or room")


# ---------------------------------------------------------------- Screen capture (active, all, or named screen)
def capture_screen(screen=""):
    """JPEG screenshot (<=1568 px): active monitor when `screen` is empty, full desktop for 'all',
    or cropped cleanly to the requested screen ('tv', 'main', 'left', 'laptop', connector)."""
    from PIL import Image
    config.RUNTIME.mkdir(parents=True, exist_ok=True)
    shot = config.RUNTIME / "screen.png"
    shot.unlink(missing_ok=True)
    want = (screen or "").strip().lower()
    screens, target_scr = [], None
    if want and want != "all":
        try:
            screens = _enrich_screens(_kwin(_KWIN_LIST_JS).get("screens") or [])
            target_scr = resolve_screen(screens, want)
        except Exception:
            screens, target_scr = [], None
    # If only 1 screen is active (e.g. TV focus mode) and it matches `want`, `-m` is 10x faster than `-f`
    use_single = (not want) or (target_scr is not None and len(screens) == 1)
    flag = "-m" if use_single else "-f"
    subprocess.run(["spectacle", "-b", "-n", flag, "-o", str(shot)],
                   capture_output=True, text=True, timeout=15, check=False)
    for _ in range(30):
        if shot.exists() and shot.stat().st_size > 0:
            break
        time.sleep(0.1)
    if not shot.exists():
        raise RuntimeError("the screenshot failed")
    img = Image.open(shot).convert("RGB")
    if not use_single and target_scr and screens:
        try:
            min_x = min(s["x"] for s in screens)
            min_y = min(s["y"] for s in screens)
            max_x = max(s["x"] + s["width"] for s in screens)
            max_y = max(s["y"] + s["height"] for s in screens)
            sx = img.width / max(1, max_x - min_x)
            sy = img.height / max(1, max_y - min_y)
            box = (
                max(0, int(round((target_scr["x"] - min_x) * sx))),
                max(0, int(round((target_scr["y"] - min_y) * sy))),
                min(img.width, int(round((target_scr["x"] + target_scr["width"] - min_x) * sx))),
                min(img.height, int(round((target_scr["y"] + target_scr["height"] - min_y) * sy))),
            )
            if box[2] > box[0] + 100 and box[3] > box[1] + 100:
                img = img.crop(box)
        except Exception as e:
            log.debug("screen crop fallback to full desktop: %s", e)
    img.thumbnail((1568, 1568))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    shot.unlink(missing_ok=True)
    return base64.standard_b64encode(buf.getvalue()).decode()
