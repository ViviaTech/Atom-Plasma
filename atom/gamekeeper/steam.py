"""Steam: libraries, installed apps, running games, shader caches and logs,
and launch options in localconfig.vdf (edited only while Steam is closed)."""

import os
import re
import shutil
import time
from collections import Counter
from pathlib import Path

from . import paths

# ---------------------------------------------------------------- processes

def _procs():
    me = os.getpid()
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == me:
            continue
        try:
            with open(f"/proc/{d}/cmdline", "rb") as f:
                cmd = f.read().split(b"\0")
            with open(f"/proc/{d}/comm") as f:
                comm = f.read().strip()
        except OSError:
            continue
        yield int(d), comm, [c.decode("utf-8", "replace") for c in cmd if c]


def steam_running():
    return any(comm == "steam" for _, comm, _ in _procs())


def running_games():
    """{appid: pid} of games Steam is running (its `reaper SteamLaunch AppId=N`)."""
    games = {}
    for pid, comm, cmd in _procs():
        if comm != "reaper" and not (cmd and cmd[0].endswith("/reaper")):
            continue
        if "SteamLaunch" not in cmd:
            continue
        for c in cmd:
            if c.startswith("AppId="):
                games[c[6:]] = pid
    return games


def processes_using(path):
    """PIDs whose command line mentions `path` (a compat tool in use)."""
    p = str(path)
    return [pid for pid, _, cmd in _procs() if any(p in c for c in cmd)]


# ---------------------------------------------------------------- libraries

def libraries():
    root = paths.steam_root()
    libs = [root]
    vdf = root / "steamapps/libraryfolders.vdf"
    try:
        for m in re.finditer(r'"path"\s+"((?:[^"\\]|\\.)*)"', vdf.read_text(errors="replace")):
            p = Path(m.group(1).replace("\\\\", "\\"))
            if p not in libs and (p / "steamapps").is_dir():
                libs.append(p)
    except OSError:
        pass
    return libs


def installed_apps():
    """{appid: {"name", "installdir", "library"}}."""
    apps = {}
    for lib in libraries():
        for acf in (lib / "steamapps").glob("appmanifest_*.acf"):
            try:
                t = acf.read_text(errors="replace")
            except OSError:
                continue
            get = lambda k: (re.search(rf'"{k}"\s+"([^"]*)"', t) or [None, ""])[1]
            appid = get("appid")
            if appid:
                apps[appid] = {"name": get("name"), "installdir": get("installdir"),
                               "library": str(lib)}
    return apps


def app_name(appid, apps=None):
    apps = apps if apps is not None else installed_apps()
    return (apps.get(str(appid)) or {}).get("name") or f"app {appid}"


def shadercache_dir(appid):
    for lib in libraries():
        d = lib / "steamapps/shadercache" / str(appid)
        if d.is_dir():
            return d
    return None


def compat_tool_dirs():
    out = []
    for base in (paths.steam_root() / "compatibilitytools.d",
                 Path("/usr/share/steam/compatibilitytools.d")):
        if base.is_dir():
            out += sorted(p for p in base.iterdir() if p.is_dir() and (p / "proton").exists())
    return out


# ---------------------------------------------------------------- shader caches

MERGED_NAME = "steamapp_merged_shader_cache.bin"
GIB4 = 4 * 1024 ** 3


def merged_caches():
    """{appid: bytes} of Steam's merged NVIDIA cache per game (largest bucket)."""
    out = {}
    for lib in libraries():
        base = lib / "steamapps/shadercache"
        if not base.is_dir():
            continue
        for app in base.iterdir():
            for f in app.glob(f"nvidiav1/GLCache/*/*/{MERGED_NAME}"):
                try:
                    out[app.name] = max(out.get(app.name, 0), f.stat().st_size)
                except OSError:
                    pass
    return out


def dir_bytes(path):
    total = 0
    for dp, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(dp, name)).st_blocks * 512
            except OSError:
                pass
    return total


def shadercache_usage():
    """[(appid, total_bytes, video_bytes)] for every game's shader cache."""
    rows = []
    for lib in libraries():
        base = lib / "steamapps/shadercache"
        if not base.is_dir():
            continue
        for app in base.iterdir():
            video = 0
            v = app / "transcoded_video.foz"
            if v.exists():
                video = v.stat().st_blocks * 512
            rows.append((app.name, dir_bytes(app), video))
    return sorted(rows, key=lambda r: -r[1])


RE_TS = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\]")
RE_APPPATH = re.compile(r"/shadercache/(\d+)/")
RE_START = re.compile(r"Starting processing job for app (\d+)")
RE_REPLAY = re.compile(r"Still replaying (\d+) \((\d+)%, (\d+)/(\d+)\)")
RE_DONE = re.compile(r"\[ App ID (\d+) \] fossilize_replay completed")
RE_KILLED = re.compile(r"\[ App ID (\d+) \] fossilize_replay wait\(\) returned exit code")


def parse_shader_log(text, cur_app=None):
    """Return (mismatches per app, replay status per app, last app seen).

    Steam's NVIDIA cache merge logs "Mismatching key!" when it corrupts a
    merged cache (steam-for-linux#13622); those lines carry no app id, so they
    are credited to the last shadercache path mentioned before them.
    """
    mism, replay = Counter(), {}
    for line in text.splitlines():
        m = RE_TS.match(line)
        ts = m.group(1) if m else None
        m = RE_APPPATH.search(line)
        if m:
            cur_app = m.group(1)
        if "Mismatching key!" in line and cur_app:
            mism[cur_app] += 1
            continue
        if (m := RE_START.search(line)):
            replay[m.group(1)] = {"state": "running", "pct": 0, "done": 0, "total": 0, "ts": ts}
        elif (m := RE_REPLAY.search(line)):
            r = replay.setdefault(m.group(1), {})
            r.update(state="running", pct=int(m.group(2)), done=int(m.group(3)),
                     total=int(m.group(4)), ts=ts)
        elif (m := RE_DONE.search(line)):
            replay.setdefault(m.group(1), {}).update(state="completed", ts=ts)
        elif (m := RE_KILLED.search(line)):
            replay.setdefault(m.group(1), {}).update(state="skipped", ts=ts)
    return mism, replay, cur_app


def scan_shader_log(st):
    """Read shader_log.txt from where the last scan stopped."""
    f = paths.steam_root() / "logs/shader_log.txt"
    mem = st.setdefault("shader_log", {})
    try:
        s = f.stat()
    except OSError:
        return Counter(), {}
    off = mem.get("offset", 0)
    if mem.get("inode") != s.st_ino or s.st_size < off:
        off = 0
    with f.open("rb") as fh:
        fh.seek(off)
        data = fh.read()
    mism, replay, cur = parse_shader_log(data.decode("utf-8", "replace"), mem.get("app"))
    mem.update(inode=s.st_ino, offset=off + len(data), app=cur)
    rp = st.setdefault("replay", {})
    for app, r in replay.items():
        rp.setdefault(app, {}).update(r)
    return mism, replay


# ---------------------------------------------------------------- localconfig.vdf

_TOKEN = re.compile(r'\s+|//[^\n]*|"((?:[^"\\]|\\.)*)"|([{}])')


def _tokens(text):
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise ValueError(f"unexpected VDF text at offset {pos}")
        if m.group(1) is not None:
            yield "s", m.group(1), m.start(), m.end()
        elif m.group(2):
            yield m.group(2), None, m.start(), m.end()
        pos = m.end()


def vdf_unescape(s):
    return re.sub(r'\\(.)', lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), s)


def vdf_escape(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def find_app_block(text, appid):
    """Locate apps/<appid> under Software/Valve/Steam in localconfig.vdf.

    Returns {"open": end of "{", "close": start of "}", "launch": (start, end,
    value) or None} or None when the app has no block.
    """
    stack, pending, found = [], None, None
    for kind, val, s, e in _tokens(text):
        if kind == "s":
            if pending is None:
                pending = val
            else:
                if (found and found.get("close") is None and len(stack) == found["depth"]
                        and pending.lower() == "launchoptions"):
                    found["launch"] = (s, e, vdf_unescape(val))
                pending = None
        elif kind == "{":
            if pending is None:
                raise ValueError("VDF block without a key")
            stack.append(pending)
            pending = None
            low = [k.lower() for k in stack]
            if (found is None and len(low) >= 3 and low[-1] == str(appid)
                    and low[-2] == "apps" and low[-3] == "steam"):
                found = {"open": e, "close": None, "launch": None, "depth": len(stack)}
        else:  # "}"
            if found and found.get("close") is None and len(stack) == found["depth"]:
                found["close"] = s
            if not stack:
                raise ValueError("unbalanced VDF")
            stack.pop()
    return found


def set_launch_options_text(text, appid, value):
    """Return text with apps/<appid>/LaunchOptions set to value (None if no block)."""
    b = find_app_block(text, appid)
    if not b:
        return None
    quoted = f'"{vdf_escape(value)}"'
    if b["launch"]:
        s, e, _ = b["launch"]
        return text[:s] + quoted + text[e:]
    # insert as the block's first key, matching the next line's indent
    after = text[b["open"]:]
    m = re.match(r"\n([ \t]*)", after)
    indent = m.group(1) if m else "\t\t\t\t\t\t"
    return text[:b["open"]] + f'\n{indent}"LaunchOptions"\t\t{quoted}' + after


def localconfigs():
    return sorted((paths.steam_root() / "userdata").glob("*/config/localconfig.vdf"))


def get_launch_options(appid):
    """{localconfig path: value or None} for users that have the app."""
    out = {}
    for f in localconfigs():
        try:
            b = find_app_block(f.read_text(errors="replace"), appid)
        except (OSError, ValueError):
            continue
        if b:
            out[str(f)] = b["launch"][2] if b["launch"] else None
    return out


def set_launch_options(appid, value):
    """Write LaunchOptions for appid in every user's localconfig (Steam must be closed)."""
    if steam_running():
        raise RuntimeError("Steam is running: it rewrites localconfig.vdf on exit. Close Steam first.")
    changed = []
    for f in localconfigs():
        text = f.read_text(errors="replace")
        new = set_launch_options_text(text, appid, value)
        if new is None or new == text:
            continue
        bak = f.with_name(f"localconfig.vdf.gamekeeper-{time.strftime('%Y%m%d-%H%M%S')}.bak")
        shutil.copy2(f, bak)
        tmp = f.with_suffix(".vdf.gk-tmp")
        tmp.write_text(new)
        os.replace(tmp, f)
        changed.append(str(f))
        paths.log(f"launch options for {appid} in {f}: {value!r} (backup {bak.name})")
    return changed
