"""Proton builds: component versions, and keeping DW-Proton current.

DW-Proton (Dawn Winery, made for anime/gacha games like Wuthering Waves) lives
in compatibilitytools.d as "DW-Proton Latest", the internal name Steam maps
games to. An update installs the new release under that same name, so games
switch without touching Steam, and keeps the old build as "DW-Proton Previous"
(selectable in Steam after a restart; `gamekeeper rollback` swaps them back).
"""

import hashlib
import json
import os
import re
import shutil
import tarfile
import time
import urllib.request
from pathlib import Path

from . import paths, steam

UA = "gamekeeper/1.0 (+local Proton updater)"

DW = {
    "label": "DW-Proton",
    "latest": "DW-Proton Latest",
    "previous": "DW-Proton Previous",
    "api": "https://dawn.wine/api/v1/repos/dawn-winery/dwproton/releases?limit=10",
    "asset": re.compile(r"^dwproton-[\d.]+-\d+-x86_64\.tar\.xz$"),
}

VDF_TEMPLATE = '''"compatibilitytools"
{{
  "compat_tools"
  {{
    "{name}" // Internal name (managed by gamekeeper; games map to this)
    {{
      "install_path" "."
      "display_name" "{name}"
      "from_oslist"  "windows"
      "to_oslist"    "linux"
    }}
  }}
}}
'''

# ---------------------------------------------------------------- versions

def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "")))


def vbelow(a, b):
    """a < b, comparing dotted numbers (missing parts count as 0)."""
    ta, tb = list(vtuple(a)), list(vtuple(b))
    n = max(len(ta), len(tb))
    return ta + [0] * (n - len(ta)) < tb + [0] * (n - len(tb))


def _dll_version(dll):
    try:
        data = Path(dll).read_bytes()
    except OSError:
        return None
    m = re.search(rb"\x00(\d+\.\d+\.\d+)\x00", data)
    return m.group(1).decode() if m else None


def tool_versions(tool):
    """{"proton", "vkd3d", "dxvk"} of a Proton build directory (cached by mtime)."""
    tool = Path(tool)
    wine = tool / "files/lib/wine"
    key = str(tool)
    try:
        stamp = max((tool / "version").stat().st_mtime, (tool / "proton").stat().st_mtime)
    except OSError:
        stamp = 0
    cache_f = paths.CACHE_DIR / "tool-versions.json"
    try:
        cache = json.loads(cache_f.read_text())
    except (OSError, ValueError):
        cache = {}
    hit = cache.get(key)
    if hit and hit.get("stamp") == stamp:
        return hit["v"]
    v = {"proton": None, "vkd3d": None, "dxvk": None}
    try:
        v["proton"] = (tool / "version").read_text().split()[-1]
    except (OSError, IndexError):
        pass
    v["vkd3d"] = _dll_version(wine / "vkd3d-proton/x86_64-windows/d3d12core.dll")
    try:
        m = re.search(r"\(v(\d+\.\d+(?:\.\d+)?)", (wine / "dxvk/version").read_text())
        v["dxvk"] = m.group(1) if m else None
    except OSError:
        pass
    cache[key] = {"stamp": stamp, "v": v}
    try:
        paths.write_json(cache_f, cache)
    except OSError:
        pass
    return v


def tool_from_argv(argv):
    """The Proton directory a Steam launch command will use, if any."""
    for a in argv:
        if a.endswith("/proton") and os.path.isfile(a):
            return Path(a).parent
    return None


# ---------------------------------------------------------------- DW-Proton

def compat_dir():
    return paths.steam_root() / "compatibilitytools.d"


def installed_tag(tool_dir):
    try:
        return (Path(tool_dir) / "version").read_text().split()[-1]
    except (OSError, IndexError):
        return None


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=timeout)


def latest_release(spec=DW):
    """Newest stable release: {"tag", "url", "sha_url", "size", "notes", "date"}."""
    with _get(spec["api"]) as r:
        releases = json.load(r)
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        assets = {a["name"]: a for a in rel.get("assets", [])}
        tar = next((a for n, a in assets.items() if spec["asset"].match(n)), None)
        sha = assets.get(tar["name"].replace(".tar.xz", ".sha512sum")) if tar else None
        if tar and sha:
            return {"tag": rel["tag_name"], "url": tar["browser_download_url"],
                    "sha_url": sha["browser_download_url"], "size": tar.get("size", 0),
                    "notes": (rel.get("body") or "").strip(), "date": rel.get("published_at")}
    return None


def _write_vdf(tool_dir, name):
    (Path(tool_dir) / "compatibilitytool.vdf").write_text(VDF_TEMPLATE.format(name=name))


def _download(url, dest, expect_sha512):
    h = hashlib.sha512()
    tmp = dest.with_suffix(dest.suffix + ".part")
    with _get(url, timeout=60) as r, tmp.open("wb") as f:
        while chunk := r.read(1 << 20):
            h.update(chunk)
            f.write(chunk)
    if h.hexdigest() != expect_sha512:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("checksum mismatch, download discarded")
    os.replace(tmp, dest)


def busy(spec=DW):
    """Why updating now would be unsafe (a game running), or None."""
    games = steam.running_games()
    if games:
        return f"a game is running (app {', '.join(games)})"
    latest = compat_dir() / spec["latest"]
    if steam.processes_using(latest):
        return f"{spec['latest']} is in use"
    return None


def update(st, spec=DW, force_tag=None, log=paths.log):
    """Install the newest release as spec['latest'] if it is newer. Returns a
    status dict {"changed", "from", "to", "why"}."""
    base = compat_dir()
    latest_dir = base / spec["latest"]
    if not latest_dir.is_dir():
        return {"changed": False, "why": f"{spec['latest']} not installed"}
    cur = installed_tag(latest_dir)
    rel = latest_release(spec)
    mem = st.setdefault("proton", {}).setdefault(spec["label"], {})
    mem.update(checked=time.strftime("%Y-%m-%d %H:%M"), newest=rel and rel["tag"])
    if not rel:
        return {"changed": False, "why": "no release found"}
    target = force_tag or rel["tag"]
    if cur and not force_tag and not vbelow(cur, target):
        return {"changed": False, "why": "up to date", "from": cur}
    if not force_tag and mem.get("skip_tag") == target:
        return {"changed": False, "why": f"{target} was rolled back; waiting for a newer one"}
    why = busy(spec)
    if why:
        return {"changed": False, "why": f"postponed: {why}"}
    free = shutil.disk_usage(base).free
    if free < 4 * 1024 ** 3:
        return {"changed": False, "why": f"postponed: only {paths.human_bytes(free)} free"}

    log(f"{spec['label']}: updating {cur} -> {target}")
    with _get(rel["sha_url"]) as r:
        expect = r.read().decode().split()[0].lower()
    dl_dir = base / ".gamekeeper-download"
    shutil.rmtree(dl_dir, ignore_errors=True)
    dl_dir.mkdir()
    try:
        tarball = dl_dir / Path(rel["url"]).name
        _download(rel["url"], tarball, expect)
        with tarfile.open(tarball) as tf:
            # "tar" filter: no absolute or escaping member paths, but symlinks
            # to absolute targets stay allowed (the prefix template's z: -> /).
            tf.extractall(dl_dir / "x", filter="tar")
        tops = [p for p in (dl_dir / "x").iterdir() if p.is_dir()]
        if len(tops) != 1 or not (tops[0] / "proton").exists():
            raise RuntimeError("unexpected archive layout")
        new = tops[0]
        if installed_tag(new) is None:
            raise RuntimeError("archive has no version file")
        _write_vdf(new, spec["latest"])
        if steam.running_games():  # re-check right before the swap
            raise RuntimeError("a game started during the download")
        prev = base / spec["previous"]
        trash = dl_dir / "old-previous"
        if prev.exists():
            os.rename(prev, trash)
        os.rename(latest_dir, prev)
        _write_vdf(prev, spec["previous"])
        try:
            os.rename(new, latest_dir)
        except OSError:
            os.rename(prev, latest_dir)  # put the old one back
            _write_vdf(latest_dir, spec["latest"])
            raise
    finally:
        shutil.rmtree(dl_dir, ignore_errors=True)
    mem.update(installed=target, previous=cur, updated=time.strftime("%Y-%m-%d %H:%M"),
               notes=rel["notes"][:1500])
    mem.pop("skip_tag", None)
    log(f"{spec['label']}: now {target} (previous {cur} kept as '{spec['previous']}')")
    return {"changed": True, "from": cur, "to": target, "notes": rel["notes"]}


def rollback(st, spec=DW):
    """Swap Latest and Previous; remember not to re-install the rolled-back tag."""
    base = compat_dir()
    latest, prev = base / spec["latest"], base / spec["previous"]
    if not prev.is_dir():
        raise RuntimeError(f"no '{spec['previous']}' to roll back to")
    why = busy(spec)
    if why:
        raise RuntimeError(f"not now: {why}")
    bad, good = installed_tag(latest), installed_tag(prev)
    tmp = base / ".gamekeeper-swap"
    os.rename(latest, tmp)
    os.rename(prev, latest)
    os.rename(tmp, prev)
    _write_vdf(latest, spec["latest"])
    _write_vdf(prev, spec["previous"])
    mem = st.setdefault("proton", {}).setdefault(spec["label"], {})
    mem.update(installed=good, previous=bad, skip_tag=bad,
               rolled_back=time.strftime("%Y-%m-%d %H:%M"))
    paths.log(f"{spec['label']}: rolled back {bad} -> {good}; {bad} won't be re-installed")
    return bad, good
