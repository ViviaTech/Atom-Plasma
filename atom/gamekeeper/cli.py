"""Command line."""

import argparse
import re
import shlex
import sys
import time
from pathlib import Path

from . import __version__, check, launch, paths, profiles, proton, report, sampler, steam

BIN = str(paths.HOME / ".local/bin/gamekeeper")
ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def split_launch_options(lo):
    """'A=1 game-performance %command% -x' -> ({'A': '1'}, True, ['%command%', '-x'])."""
    tokens = shlex.split(lo or "")
    env = {}
    while tokens and ENV_RE.match(tokens[0]):
        k, v = tokens.pop(0).split("=", 1)
        env[k] = v
    perf = bool(tokens) and Path(tokens[0]).name == "game-performance"
    if perf:
        tokens.pop(0)
    if "%command%" not in tokens:
        tokens = ["%command%"] + tokens  # bare options are game arguments
    return env, perf, tokens


def adopt(appid, dry=False):
    los = steam.get_launch_options(appid)
    if not los:
        raise SystemExit(f"app {appid} has no entry in Steam's localconfig.vdf (launch it once first)")
    cur = next(iter(los.values())) or ""
    if "gamekeeper" in cur:
        print(f"already adopted: {cur}")
        return 0
    env, perf, rest = split_launch_options(cur)
    data = profiles.load()
    g = profiles.game(data, appid)
    name = steam.app_name(appid)
    if g is None:
        if not dry:
            profiles.append_game_section(appid, name, env)
        keep = {}
    else:  # env the profile doesn't already carry stays in the launch options
        keep = {k: v for k, v in env.items() if (g.get("env") or {}).get(k) != v}
    prefix = " ".join(f"{k}={shlex.quote(v)}" for k, v in keep.items())
    new = " ".join(p for p in (prefix, BIN, "run", shlex.join(rest)) if p)
    print(f"{name} ({appid})\n  was: {cur or '(empty)'}\n  now: {new}")
    if not perf:
        print("  note: game-performance was not in use; the profile's `performance` option decides now")
    if dry:
        return 0
    if steam.steam_running():
        st = paths.load_state()
        st.setdefault("pending_adopt", {})[str(appid)] = time.strftime("%Y-%m-%d %H:%M")
        paths.save_state(st)
        print("  Steam is running (it rewrites localconfig.vdf when it exits), so this is queued:\n"
              "  it is applied automatically right after Steam closes.")
        return 0
    steam.set_launch_options(appid, new)
    st = paths.load_state()
    (st.get("pending_adopt") or {}).pop(str(appid), None)
    st.setdefault("adopted", {})[str(appid)] = {"original": cur, "new": new,
                                                "when": time.strftime("%Y-%m-%d %H:%M")}
    paths.save_state(st)
    return 0


def apply_pending(wait=0):
    """Apply adoptions queued while Steam was running (path unit + timer).
    wait: seconds to wait for a closing Steam to finish exiting."""
    st = paths.load_state()
    pending = list((st.get("pending_adopt") or {}))
    if not pending:
        return 0
    deadline = time.time() + wait
    while steam.steam_running():
        if time.time() >= deadline:
            return 0
        time.sleep(2)
    for appid in pending:
        try:
            adopt(appid)
            paths.notify("Game Keeper", f"{steam.app_name(appid)} now launches through Game Keeper.")
        except (SystemExit, Exception) as e:
            paths.log(f"pending adopt {appid} failed: {e}")
            st = paths.load_state()
            st.setdefault("pending_adopt", {}).pop(appid, None)
            paths.save_state(st)
    return 0


def unadopt(appid):
    st = paths.load_state()
    a = (st.get("adopted") or {}).get(str(appid))
    if not a:
        raise SystemExit(f"app {appid} was not adopted by gamekeeper")
    steam.set_launch_options(appid, a["original"])
    st["adopted"].pop(str(appid))
    paths.save_state(st)
    print(f"restored launch options: {a['original'] or '(empty)'}")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "run":  # no argparse: %command% args may look like flags
        return launch.run(argv[1:])
    ap = argparse.ArgumentParser(prog="gamekeeper", description="Keeps Steam/Proton games tuned.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="Steam launch options: gamekeeper run %%command%%")
    c = sub.add_parser("check", help="run the watcher now (what the timer does)")
    c.add_argument("--offline", action="store_true", help="skip the Proton release check")
    s0 = sub.add_parser("status", help="Proton builds, cache health, games, last sessions")
    s0.add_argument("--json", action="store_true", help="as JSON (Atom Settings reads it)")
    r = sub.add_parser("report", help="summary of a game's last session")
    r.add_argument("target", nargs="?", help="appid or session .json (default: newest)")
    a = sub.add_parser("adopt", help="switch a game's launch options to gamekeeper (Steam closed)")
    a.add_argument("appid")
    a.add_argument("--dry-run", action="store_true")
    u = sub.add_parser("unadopt", help="restore a game's original launch options (Steam closed)")
    u.add_argument("appid")
    sub.add_parser("rollback", help="swap DW-Proton Latest and Previous")
    sub.add_parser("_pending", help=argparse.SUPPRESS)
    pc = sub.add_parser("cache", help="private NVIDIA cache for a game: on|off")
    pc.add_argument("appid")
    pc.add_argument("mode", choices=["on", "off"])
    s = sub.add_parser("_sample", help=argparse.SUPPRESS)
    s.add_argument("--pid", type=int, required=True)
    s.add_argument("--start", required=True)
    s.add_argument("--meta", required=True)
    s.add_argument("--interval", type=float, default=5.0)
    sub.add_parser("version")
    ns = ap.parse_args(argv)

    if ns.cmd == "check":
        return check.check(network=not ns.offline)
    if ns.cmd == "status":
        if ns.json:
            import json
            print(json.dumps(report.summary()))
        else:
            report.status()
        return 0
    if ns.cmd == "report":
        return report.report(ns.target)
    if ns.cmd == "adopt":
        return adopt(ns.appid, ns.dry_run)
    if ns.cmd == "_pending":
        return apply_pending(wait=30)
    if ns.cmd == "unadopt":
        return unadopt(ns.appid)
    if ns.cmd == "rollback":
        with paths.lock() as ok:
            if not ok:
                raise SystemExit("a gamekeeper check is running; try again in a minute")
            st = paths.load_state()
            bad, good = proton.rollback(st)
            paths.save_state(st)
        print(f"DW-Proton Latest is now {good} again ({bad} kept as Previous and skipped "
              "until a newer release comes out)")
        return 0
    if ns.cmd == "cache":
        st = paths.load_state()
        pcache = st.setdefault("private_cache", {})
        if ns.mode == "on":
            pcache[ns.appid] = {"since": time.strftime("%Y-%m-%d %H:%M"), "reason": "set by hand"}
        else:
            pcache.pop(ns.appid, None)
            st.setdefault("cache_warned", {})[ns.appid] = time.strftime("%Y-%m-%d %H:%M")
        paths.save_state(st)
        print(f"private NVIDIA cache for {ns.appid}: {ns.mode} (from the next launch)")
        return 0
    if ns.cmd == "_sample":
        sampler.sample(ns.pid, ns.start, ns.meta, ns.interval)
        return 0
    if ns.cmd == "version":
        print(__version__)
        return 0
    return 2
