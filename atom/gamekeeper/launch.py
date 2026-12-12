"""`gamekeeper run %command%`: the Steam launch-options wrapper.

Golden rule: a game must always start. Anything that goes wrong while preparing
falls back to launching the command as given (still under game-performance).
"""

import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

from . import paths, profiles, proton, steam

BIN = paths.BIN


def _proc_start(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def _with_performance(argv):
    if any(os.path.basename(a) == "game-performance" for a in argv[:3]):
        return argv
    gp = shutil.which("game-performance")
    return [gp] + argv if gp else argv


def mangohud_conf(appid):
    """MangoHud config that only logs fps. MangoHud logs only while its HUD is
    shown (`no_display` stops autostart logging, checked 2026-12-11), so the HUD
    is shown fully transparent instead."""
    out_dir = paths.FPS_LOGS / str(appid)
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# gamekeeper: fps log only; the HUD is drawn fully transparent",
             "fps", "frametime", "alpha=0.0", "background_alpha=0.0",
             "autostart_log=1", "log_interval=200", f"output_folder={out_dir}"]
    conf = paths.CACHE_DIR / "mangohud" / f"{appid}.conf"
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text("\n".join(lines) + "\n")
    return conf, out_dir


def _driver():
    try:
        return Path("/sys/module/nvidia/version").read_text().strip()
    except OSError:
        return None


def prepare(argv, base_env):
    """Return (env, final argv, info) for a launch."""
    appid = base_env.get("SteamAppId") or base_env.get("SteamGameId") or "0"
    data = profiles.load()
    tool = proton.tool_from_argv(argv)
    versions = proton.tool_versions(tool) if tool else {}
    ctx = {"gpu": profiles.gpu_vendor(), "tool": tool.name if tool else "", **versions}
    planned, notes, opts = profiles.plan(data, appid, ctx)
    env, applied, kept = profiles.apply_env(base_env, planned)
    st = paths.load_state()

    private = opts["private_nvidia_cache"] or appid in (st.get("private_cache") or {})
    if private:
        d = paths.CACHE_DIR / "nvidia" / appid
        d.mkdir(parents=True, exist_ok=True)
        env["__GL_SHADER_DISK_CACHE_PATH"] = str(d)
        env["__GL_SHADER_DISK_CACHE_APP_NAME"] = "gamekeeper_shader_cache"
        env["__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"] = "1"
        env.setdefault("__GL_SHADER_DISK_CACHE_SIZE", "12000000000")
        env.pop("__GL_SHADER_DISK_CACHE_READ_ONLY_APP_NAME", None)
        cache_watch = d
    else:
        sc = steam.shadercache_dir(appid)
        cache_watch = Path(env.get("__GL_SHADER_DISK_CACHE_PATH") or (sc / "nvidiav1" if sc else ""))

    fps_dir = None
    if opts["fps_log"] and "MANGOHUD" not in base_env and "MANGOHUD_CONFIG" not in base_env:
        conf, fps_dir = mangohud_conf(appid)
        env["MANGOHUD"] = "1"
        env["MANGOHUD_CONFIGFILE"] = str(conf)
        applied["MANGOHUD"] = "1 (fps log, invisible HUD)"

    final = _with_performance(argv) if opts["performance"] else list(argv)
    info = {
        "appid": appid, "name": (profiles.game(data, appid) or {}).get("name"),
        "start": time.time(), "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tool": str(tool) if tool else None, "versions": versions, "gpu": ctx["gpu"],
        "driver": _driver(), "applied": applied, "kept_from_launch_options": kept,
        "notes": notes, "private_nvidia_cache": private, "cache_watch": str(cache_watch),
        "fps_dir": str(fps_dir) if fps_dir else None, "options": opts,
    }
    return env, final, info


def _start_sampler(info):
    paths.SESSIONS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    meta = paths.SESSIONS / f"{info['appid']}-{stamp}.json"
    info["session"] = str(meta)
    paths.write_json(meta, info)
    pid = os.getpid()
    cmd = [sys.executable, str(BIN), "_sample", "--pid", str(pid),
           "--start", str(_proc_start(pid)), "--meta", str(meta)]
    # A transient user service: outside Steam's process tree, so Steam never
    # waits for it and "Stop" in Steam doesn't cut the summary short.
    try:
        r = subprocess.run(["systemd-run", "--user", "--quiet", "--collect",
                            f"--unit=gamekeeper-session-{info['appid']}-{stamp}",
                            "-p", "Nice=10", *cmd],
                           timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if r.returncode == 0:
            return
        paths.log(f"run: systemd-run failed ({r.stderr.decode().strip()}), sampling as a child")
    except (OSError, subprocess.SubprocessError) as e:
        paths.log(f"run: systemd-run unavailable ({e}), sampling as a child")
    subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def run(args):
    dry = False
    while args and args[0] in ("--dry-run", "--"):
        dry = dry or args[0] == "--dry-run"
        args = args[1:]
    if not args:
        print("usage: gamekeeper run [--dry-run] %command%", file=sys.stderr)
        return 2
    base = dict(os.environ)
    try:
        env, final, info = prepare(args, base)
        if not dry and info["options"]["session_log"]:
            try:
                _start_sampler(info)
            except Exception as e:  # sampling is optional
                paths.log(f"run: sampler not started: {e!r}")
        paths.log(f"{'dry-run' if dry else 'run'} {info['appid']} {info.get('name') or ''}: tool={info['tool']} "
                  f"versions={info['versions']} applied={info['applied']} "
                  f"kept={info['kept_from_launch_options']} private_cache={info['private_nvidia_cache']}")
    except Exception:
        paths.log("run: preparing failed, launching unchanged:\n" + traceback.format_exc())
        env, final, info = base, _with_performance(list(args)), {"error": True}
    if dry:
        print(json.dumps(info, indent=2, default=str))
        print("exec:", final)
        return 0
    os.execvpe(final[0], final, env)
