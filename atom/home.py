"""The launcher's own data (com.viviatech.launcher, "Atom Home"), what Kicker's models don't carry:

  games   Steam's art for the installed games (the library cache: cover, hero banner, logo, header), keyed
          by the desktop file Steam made for each game (Exec ... steam://rungameid/<appid>); art picked in Steam
          (its grid folders) wins, and is a non-Steam game's only art
  usage   when each app was last used and how much (KActivities' score cache, what Kicker's recents read),
          keyed by desktop file id
  each game also carries Steam's own `played` (minutes) and `lastPlayed` (unix time) when Steam has them
  (userdata/<id>/config/localconfig.vdf, read only: the most recent of its accounts wins)

`rice.py launcher-data` writes it to ~/.cache/rice/launcher.json (atomically, only when it changed): the
launcher runs it as it opens and reads the file live (WatchedJson). Nothing here is slow: a directory walk
of the games' art and one read-only query."""
import json
import os
import re
import sqlite3
from contextlib import closing
import time
from pathlib import Path

from . import util

HOME = Path.home()
STEAM_CACHE = HOME / ".local/share/Steam/appcache/librarycache"
STEAM_USERDATA = HOME / ".local/share/Steam/userdata"
ACTIVITY_DB = HOME / ".local/share/kactivitymanagerd/resources/database"
OUT = util.CACHE / "launcher.json"

# the art's file names, best first: newer games keep them in hashed subfolders, older ones flat
ART = {"portrait": ("library_600x900.jpg", "library_capsule.jpg"), "hero": ("library_hero.jpg",),
       "logo": ("logo.png",), "header": ("library_header.jpg", "header.jpg")}


def app_dirs():
    """Where desktop files live, the user's first (XDG_DATA_HOME, then XDG_DATA_DIRS)."""
    data_home = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share")
    dirs = [data_home / "applications"]
    for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs.append(Path(d) / "applications")
    return [d for d in dirs if d.is_dir()]


def steam_games(dirs=None):
    """desktop id -> Steam appid, for the desktop files Steam made (their Exec runs steam://rungameid/N)."""
    out = {}
    for d in dirs if dirs is not None else app_dirs():
        for f in sorted(d.rglob("*.desktop")):
            did = str(f.relative_to(d)).replace("/", "-")
            if did in out:
                continue
            try:
                m = re.search(r"^Exec=.*steam://rungameid/(\d+)", f.read_text(errors="replace"), re.M)
            except OSError:
                continue
            if m:
                out[did] = m.group(1)
    return out


def art(appid, cache=STEAM_CACHE):
    """A game's art in Steam's library cache: role -> file path ("" roles left out)."""
    root = Path(cache) / str(appid)
    if not root.is_dir():
        return {}
    files = {}
    for f in sorted(root.rglob("*")):
        if f.is_file():
            files.setdefault(f.name, f)
    out = {}
    for role, names in ART.items():
        found = next((files[n] for n in names if n in files), None)
        if found:
            out[role] = str(found)
    return out


# the art the user picked in Steam (userdata/<account>/config/grid): a non-Steam game's only art, and what Steam
# shows instead of the library cache's for a store game. Named by the 32-bit app id; a non-Steam game's rungameid
# carries it in its top half (appid << 32 | 0x02000000).
GRID = {"portrait": "p", "hero": "_hero", "logo": "_logo", "header": ""}
GRID_TYPES = (".png", ".jpg", ".jpeg")


def grid_art(appid, userdata=STEAM_USERDATA):
    """A game's custom art in Steam's grid folders: role -> file path (the most recently changed account wins)."""
    n = int(appid)
    key = str(n >> 32 if n > 0xFFFFFFFF else n)
    try:
        dirs = sorted(Path(userdata).glob("*/config/grid"), key=lambda d: d.stat().st_mtime)
    except OSError:
        return {}
    out = {}
    for d in dirs:                                  # (oldest first: the newest account wins)
        for role, suffix in GRID.items():
            found = next((d / f"{key}{suffix}{t}" for t in GRID_TYPES if (d / f"{key}{suffix}{t}").is_file()), None)
            if found:
                out[role] = str(found)
    return out


def usage(db=ACTIVITY_DB):
    """desktop id -> {"last": unix time, "score": KActivities' score}, every activity together."""
    out = {}
    try:
        with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as c:     # (a with on the connection alone commits, never closes)
            rows = c.execute("select targettedResource, cachedScore, lastUpdate from ResourceScoreCache "
                             "where targettedResource like 'applications:%'").fetchall()
    except sqlite3.Error:
        return out
    for res, score, last in rows:
        did = res[len("applications:"):]
        old = out.get(did, {"last": 0, "score": 0.0})
        out[did] = {"last": max(old["last"], int(last or 0)), "score": round(old["score"] + float(score or 0), 2)}
    return out


# A game's banner fills the launcher's top 78% (cropped to cover, from the top): how bright it gets under the
# hero's text and the rows (palette.zone_light), so the launcher's scrim is as strong as contrast needs.
# Measured once per file (LIGHT, keyed by path and modification time).
BANNER_ZONES = {"top": (0.5, 0.0, 0.87, 0.13), "hero": (0.13, 0.13, 0.55, 0.54), "rows": (0.13, 0.46, 0.87, 1.0)}
LIGHT = util.CACHE / "art-light.json"


def banner_light(path, known):
    try:
        key = f"{path}:{os.stat(path).st_mtime_ns}:{len(BANNER_ZONES)}"      # (new zones: measured again)
    except OSError:
        return None
    if key not in known:
        from . import palette
        try:
            known[key] = palette.zone_light(path, BANNER_ZONES)
        except Exception:                   # (an unreadable picture: no measure, the launcher stays careful)
            return None
    return known[key]


def steam_playtime(userdata=STEAM_USERDATA):
    """{appid: {"played": minutes, "lastPlayed": unix}} from Steam's localconfig.vdf (its "apps" section: every
    game the account launched). Text VDF, read by line: an app id opens a block, its Playtime/LastPlayed keys follow."""
    out = {}
    try:
        files = sorted(userdata.glob("*/config/localconfig.vdf"), key=lambda f: f.stat().st_mtime)
    except OSError:
        return out
    for f in files:                                 # (oldest first: the newest account wins)
        try:
            text = f.read_text(errors="replace")
        except OSError:
            continue
        app = None
        for line in text.splitlines():
            m = re.match(r'\s*"(\d+)"\s*$', line)
            if m:
                app = m.group(1)
                continue
            m = re.match(r'\s*"(Playtime|LastPlayed)"\s*"(\d+)"', line)
            if m and app:
                key = "played" if m.group(1) == "Playtime" else "lastPlayed"
                out.setdefault(app, {})[key] = int(m.group(2))
    return out


def build(dirs=None, cache=STEAM_CACHE, db=ACTIVITY_DB, userdata=STEAM_USERDATA):
    games = {}
    try:
        known = json.loads(LIGHT.read_text())
    except (OSError, ValueError):
        known = {}
    before = dict(known)
    played = steam_playtime(userdata)
    for did, appid in steam_games(dirs).items():
        a = dict(art(appid, cache), **grid_art(appid, userdata))     # (the user's pick wins, role by role, as in Steam)
        games[did] = dict(a, appid=appid, **played.get(appid, {}))
        if a.get("hero"):
            light = banner_light(a["hero"], known)
            if light:
                games[did]["light"] = light
    if known != before:
        util.write_if_changed(LIGHT, json.dumps(known) + "\n")
    return {"games": games, "usage": usage(db)}


def write():
    """`rice.py launcher-data`: write the file if anything changed; says where it is."""
    data = build()
    changed = util.write_if_changed(OUT, json.dumps(dict(data, version=1), sort_keys=True, indent=1))
    if changed:
        # the time of the last change rides along without making every run a change
        meta = OUT.with_name("launcher.updated")
        meta.write_text(str(int(time.time())))
    return str(OUT)
