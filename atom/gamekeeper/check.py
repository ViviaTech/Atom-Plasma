"""`gamekeeper check`: the periodic watcher (systemd user timer).

Each run, in order, and each step on its own (one failing never stops the rest); options.py says
which are on by default:
1. NVIDIA shader-cache environment in ~/.config/environment.d/gaming.conf (opt-in; switched off, the
   block it wrote goes)
2. NVIDIA driver changes (every shader cache starts over after one)
3. DW-Proton: install a newer release (opt-in; postponed while a game runs)
4. Steam's NVIDIA cache merge bug: games past 4 GiB or with "Mismatching key!"
   lines get a private driver cache (only games launched via gamekeeper)
5. The home NVIDIA cache's size (SKIP_CLEANUP means nothing prunes it)
"""

import re
import time
import traceback
from pathlib import Path

from . import options, paths, profiles, proton, steam

ENV_WANT = {"__GL_SHADER_DISK_CACHE_SIZE": "12000000000",
            "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1"}
BEGIN, END = "# >>> gamekeeper (managed: Atom Settings > Game Keeper)", "# <<< gamekeeper"
BLOCK = re.compile(r"# >>> gamekeeper.*?# <<< gamekeeper\n?", re.S)   # (any version of the marker)
HOME_CACHE_WARN = 20 * 1024 ** 3
NEAR = int(3.75 * 1024 ** 3)


def env_file_text(text, on=True):
    """Return text with a managed block adding whichever ENV_WANT keys are
    missing outside it (the user's own lines are left alone); on=False: without the block."""
    outside = BLOCK.sub("", text)
    missing = [k for k in ENV_WANT if on and not re.search(rf"^\s*{k}=", outside, re.M)]
    out = outside.rstrip("\n")
    if missing:
        block = "\n".join([BEGIN] + [f"{k}={ENV_WANT[k]}" for k in missing] + [END])
        out = (out + "\n" if out else "") + block
    return out + "\n" if out else ""


def step_env(st, cfg, out):
    on = cfg["nvidia_cache_env"]
    f = paths.ENV_FILE
    if not on and not f.exists():
        return
    old = f.read_text() if f.exists() else ""
    new = env_file_text(old, on)
    if new != old:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(new)
        st["env_changed"] = time.strftime("%Y-%m-%d %H:%M")
        out.append(f"updated {f} (takes effect at the next login)")


def step_driver(st, cfg, out, note):
    if not cfg["driver_notice"]:
        return
    try:
        ver = Path("/sys/module/nvidia/version").read_text().strip()
    except OSError:
        return
    old = st.get("nvidia_driver")
    st["nvidia_driver"] = ver
    if old and old != ver:
        out.append(f"NVIDIA driver {old} -> {ver}")
        note(f"NVIDIA driver {old} → {ver}",
             "Every shader cache starts over: the first session of each game may stutter. "
             "For DX12 games, letting Steam finish \"Processing Vulkan shaders\" helps.")


def step_proton(st, cfg, out, note):
    if not cfg["proton_autoupdate"]:
        return
    before = proton.tool_versions(proton.compat_dir() / proton.DW["latest"])
    r = proton.update(st)
    out.append(f"DW-Proton: {r.get('why') or ('updated ' + str(r.get('from')) + ' -> ' + str(r.get('to')))}")
    if r.get("changed"):
        after = proton.tool_versions(proton.compat_dir() / proton.DW["latest"])
        comps = [f"{k} {before.get(k)} → {after.get(k)}" for k in ("vkd3d", "dxvk")
                 if before.get(k) != after.get(k)]
        notes = " ".join(l.strip("-• ").strip() for l in r["notes"].splitlines()
                         if l.strip().startswith(("-", "•")))[:220]
        body = (notes + "\n" if notes else "")
        if comps:
            body += ", ".join(comps) + ": shaders recompile once. "
        body += "Old build kept as \"DW-Proton Previous\"; undo with: gamekeeper rollback"
        note(f"DW-Proton updated: {r['from']} → {r['to']}", body)


def step_caches(st, cfg, out, note, data):
    mism, _ = steam.scan_shader_log(st)        # (also Steam's shader processing, for status)
    if not cfg["cache_watch"]:
        return
    merged = steam.merged_caches()
    apps = steam.installed_apps()
    private = st.setdefault("private_cache", {})
    warned = st.setdefault("cache_warned", {})
    st["near_limit"] = {a: b for a, b in merged.items() if NEAR <= b}
    broken = {a: f"{mism[a]} \"Mismatching key!\" lines in Steam's shader log" for a in mism}
    for a, b in merged.items():
        if b >= steam.GIB4:
            broken.setdefault(a, f"Steam's merged cache is {paths.human_bytes(b)} (> 4 GiB)")
    for appid, reason in broken.items():
        if appid in private:
            continue
        name = steam.app_name(appid, apps)
        lo = " ".join(v or "" for v in steam.get_launch_options(appid).values())
        if "gamekeeper" in lo and profiles.game(data, appid) is not None:
            private[appid] = {"since": time.strftime("%Y-%m-%d %H:%M"), "reason": reason}
            out.append(f"{name}: private NVIDIA cache from next launch ({reason})")
            note(f"{name}: Steam's shader cache broke",
                 f"{reason} (a Steam bug). From the next launch it gets its own NVIDIA cache: "
                 "one session of compiling, then it stays warm.")
        elif appid not in warned:
            warned[appid] = time.strftime("%Y-%m-%d %H:%M")
            out.append(f"{name}: cache broken, not launched via gamekeeper")
            note(f"{name}: Steam's shader cache broke",
                 f"{reason}. It isn't launched through Game Keeper, so nothing was changed. "
                 f"To fix: close Steam, then run gamekeeper adopt {appid}")


def step_home_cache(st, cfg, out, note):
    size = steam.dir_bytes(paths.NVIDIA_HOME_CACHE) if paths.NVIDIA_HOME_CACHE.exists() else 0
    st["home_nvidia_cache"] = size
    if size > HOME_CACHE_WARN and not st.get("home_cache_warned"):
        st["home_cache_warned"] = time.strftime("%Y-%m-%d")
        note("NVIDIA shader cache is large",
             f"~/.cache/nvidia holds {paths.human_bytes(size)} (nothing prunes it). "
             "Deleting it is safe; games recompile what they need.")
    elif size < HOME_CACHE_WARN:
        st.pop("home_cache_warned", None)


def check(network=True):
    with paths.lock() as ok:
        if not ok:
            print("another gamekeeper check is running")
            return 1
        data = profiles.load()
        cfg = options.load()
        st = paths.load_state()
        out, errors = [], []

        def note(title, body):
            if cfg["notify"]:
                paths.notify(title, body)
            else:
                paths.log(f"(quiet) {title}: {body}")

        def pending():
            from . import cli
            paths.save_state(st)
            cli.apply_pending()
            st.update(paths.load_state())

        steps = [("env", lambda: step_env(st, cfg, out)),
                 ("pending adopts", pending),
                 ("driver", lambda: step_driver(st, cfg, out, note)),
                 ("caches", lambda: step_caches(st, cfg, out, note, data)),
                 ("home cache", lambda: step_home_cache(st, cfg, out, note))]
        if network:
            steps.insert(2, ("proton", lambda: step_proton(st, cfg, out, note)))
        for name, fn in steps:
            try:
                fn()
            except Exception as e:
                errors.append(f"{name}: {e}")
                paths.log(f"check {name} failed:\n{traceback.format_exc()}")
            paths.save_state(st)
        st["last_check"] = {"when": time.strftime("%Y-%m-%d %H:%M"), "out": out, "errors": errors}
        paths.save_state(st)
        for line in out + [f"error: {e}" for e in errors]:
            print(line)
        paths.log("check: " + ("; ".join(out) or "nothing to do") + (f"; errors: {errors}" if errors else ""))
        return 1 if errors else 0
