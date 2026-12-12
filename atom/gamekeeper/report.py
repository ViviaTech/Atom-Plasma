"""`gamekeeper status` and `gamekeeper report`."""

import json
import re
from pathlib import Path

from . import paths, profiles, proton, steam
from .paths import human_bytes as hb


def _sessions(appid=None):
    files = sorted(paths.SESSIONS.glob("*.json"), key=lambda p: p.stat().st_mtime)
    out = []
    for f in files:
        try:
            m = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if appid is None or str(m.get("appid")) == str(appid):
            out.append(m)
    return out


def summary():
    """What `status` prints, as data (gamekeeper status --json: Atom Settings' Game Keeper page)."""
    st = paths.load_state()
    data = profiles.load()
    apps = steam.installed_apps()
    merged = steam.merged_caches()
    private = st.get("private_cache") or {}
    pending = st.get("pending_adopt") or {}
    roles = {proton.DW["latest"]: "latest", proton.DW["previous"]: "previous"}
    tools = [{"name": t.name, "version": proton.tool_versions(t).get("proton") or "",
              "role": roles.get(t.name, "")} for t in steam.compat_tool_dirs()]
    games = []
    for appid, g in (data.get("games") or {}).items():
        lo = " ".join(v or "" for v in steam.get_launch_options(appid).values())
        done = [s for s in _sessions(appid) if s.get("summary")]
        if appid in private:
            own = paths.CACHE_DIR / "nvidia" / appid
            size = steam.dir_bytes(own) if own.is_dir() else 0
            cache = f"Own cache · {hb(size)}" if size else "Own cache, from the next launch"
        elif appid in merged:
            cache = f"Steam's cache · {hb(merged[appid])} of 4 GiB"
        else:
            cache = ""
        games.append({"appid": appid, "name": g.get("name") or steam.app_name(appid, apps),
                      "handed": "gamekeeper" in lo, "queued": appid in pending, "cache": cache,
                      "last": done[-1]["summary"].get("headline", "") if done else "",
                      "lastStarted": done[-1].get("started", "") if done else ""})
    near = st.get("near_limit") or {}
    return {
        "steam": paths.steam_root().joinpath("steamapps").is_dir(),
        "nvidia": profiles.gpu_vendor() == "nvidia",
        "driver": st.get("nvidia_driver", ""),
        "lastCheck": (st.get("last_check") or {}).get("when", ""),
        "proton": tools,
        "games": games,
        "nearLimit": [{"appid": a, "name": steam.app_name(a, apps), "size": hb(b)}
                      for a, b in near.items() if a not in (data.get("games") or {})],
    }


def status():
    st = paths.load_state()
    data = profiles.load()
    apps = steam.installed_apps()
    lc = st.get("last_check") or {}
    print(f"Game Keeper · last check {lc.get('when', 'never')}"
          + (f" · errors: {'; '.join(lc['errors'])}" if lc.get("errors") else ""))

    print("\nProton builds")
    dw = (st.get("proton") or {}).get("DW-Proton", {})
    for t in steam.compat_tool_dirs():
        v = proton.tool_versions(t)
        extra = ""
        if t.name == proton.DW["latest"]:
            newest = dw.get("newest")
            extra = f"  (newest on dawn.wine: {newest}, checked {dw.get('checked', '?')})" if newest else ""
            if dw.get("skip_tag"):
                extra += f"  [skipping rolled-back {dw['skip_tag']}]"
        elif t.name == proton.DW["previous"]:
            extra = "  (rollback: gamekeeper rollback)"
        print(f"  {t.name:<22} {v.get('proton') or '?':<30} vkd3d {v.get('vkd3d') or '?'} · dxvk {v.get('dxvk') or '?'}{extra}")

    env = paths.ENV_FILE.read_text() if paths.ENV_FILE.exists() else ""
    size = re.search(r"^__GL_SHADER_DISK_CACHE_SIZE=(\d+)", env, re.M)
    skip = re.search(r"^__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1", env, re.M)
    print(f"\nNVIDIA {st.get('nvidia_driver', '?')} · driver cache limit "
          f"{hb(int(size.group(1))) if size else 'default (1 GB)'} · cleanup "
          f"{'off' if skip else 'on'}"
          + (f" (set {st['env_changed']}, active after a re-login)" if st.get("env_changed") else "")
          + f" · ~/.cache/nvidia {hb(st.get('home_nvidia_cache', 0))}")

    merged = steam.merged_caches()
    replay = st.get("replay") or {}
    private = st.get("private_cache") or {}
    print("\nGames launched through Game Keeper")
    any_game = False
    for appid, g in (data.get("games") or {}).items():
        lo = " ".join(v or "" for v in steam.get_launch_options(appid).values())
        wrapped = "gamekeeper" in lo
        any_game = True
        name = g.get("name") or steam.app_name(appid, apps)
        pend = appid in (st.get("pending_adopt") or {})
        tag = "" if wrapped else ("  [queued: switches to gamekeeper when Steam closes]" if pend
                                  else "  [profile only: launch options do not use gamekeeper]")
        print(f"  {name} ({appid}){tag}")
        sess = _sessions(appid)
        if sess and sess[-1].get("tool"):
            last = sess[-1]
            print(f"    last launch {last.get('started')}: {Path(last['tool']).name}, "
                  f"env {last.get('applied') or {}}")
            for n in last.get("notes") or []:
                print(f"      rule {n}")
        if appid in private:
            own = paths.CACHE_DIR / "nvidia" / appid
            size = f"{hb(steam.dir_bytes(own))}, " if own.is_dir() else "not used yet, "
            print(f"    NVIDIA cache: private ({size}since {private[appid]['since']}: {private[appid]['reason']})")
        elif appid in merged:
            print(f"    NVIDIA cache: Steam merged {hb(merged[appid])} of the 4 GiB it can hold")
        r = replay.get(appid)
        if r:
            prog = f" at {r.get('pct')}% ({r.get('done')}/{r.get('total')})" if r.get("state") != "completed" else ""
            print(f"    Steam shader processing: {r.get('state')}{prog} ({r.get('ts')})")
        done = [s for s in sess if s.get("summary")]
        if done:
            print(f"    last session: {done[-1].get('started')}: {done[-1]['summary'].get('headline')}")
    if not any_game:
        print("  none (add one with: gamekeeper adopt <appid>)")

    near = st.get("near_limit") or {}
    others = [a for a in near if a not in (data.get("games") or {})]
    if others:
        print("\nOther games near Steam's 4 GiB cache limit: "
              + ", ".join(f"{steam.app_name(a, apps)} {hb(near[a])}" for a in others))
    print(f"\nLog: {paths.LOG}")


def report(target=None, compare=True):
    if target and Path(target).exists():
        sess = [json.loads(Path(target).read_text())]
    else:
        sess = [s for s in _sessions(target) if s.get("summary")]
    if not sess:
        print("no finished sessions yet")
        return 1
    s = sess[-1]
    _print_session(s)
    if compare and len(sess) > 1:
        prev = next((p for p in reversed(sess[:-1]) if p.get("applied") != s.get("applied")), sess[-2])
        print("\nCompared with", prev.get("started"), "env", prev.get("applied"))
        a, b = prev["summary"], s["summary"]
        for k, label in (("fps", "fps avg"), ("gpu_clock_avg", "GPU clock MHz"),
                         ("thermal_limited_pct", "heat-limited %"), ("shader_cache_growth_mb", "shader MB"),
                         ("vram_peak_mib", "VRAM peak MiB"), ("cpu_avg", "CPU %")):
            va = a.get(k)["avg"] if k == "fps" and a.get(k) else a.get(k)
            vb = b.get(k)["avg"] if k == "fps" and b.get(k) else b.get(k)
            if va is not None or vb is not None:
                print(f"  {label:<16} {va!s:>8} → {vb!s:<8}")
    return 0


def _print_session(s):
    sm = s["summary"]
    print(f"{s.get('name') or s.get('appid')} · {s.get('started')} · {sm.get('headline')}")
    print(f"  Proton {Path(s['tool']).name if s.get('tool') else '?'} {s.get('versions')}, "
          f"driver {s.get('driver')}, env {s.get('applied')}")
    for k in ("cpu_avg", "cpu_busiest_core_avg", "gpu_util_avg", "gpu_clock_avg", "gpu_temp_avg",
              "gpu_temp_max", "power_avg_w", "thermal_limited_pct", "power_limited_pct",
              "vram_peak_mib", "shader_cache_growth_mb", "compiling_minutes", "last_compile_minute"):
        if sm.get(k) is not None:
            print(f"  {k:<24} {sm[k]}")
    tl = sm.get("timeline") or []
    if tl:
        print("  every 10 min: from  fps  compile_MB  cpu%  gpu_MHz  temp  heat%")
        for e in tl:
            print(f"  {'':12}{e['from_min']:>5}  {e.get('fps', '-')!s:>4}  {e.get('compile_mb', 0):>9}"
                  f"  {e.get('cpu', '-')!s:>4}  {e.get('gpu_clock', '-')!s:>7}  {e.get('temp', '-')!s:>4}"
                  f"  {e.get('thermal_pct', '-')!s:>5}")
