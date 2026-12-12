"""Per-game profiles: which environment a game gets, decided at launch from
profiles.toml and the Proton build it is really started with."""

import re
import shutil
import tomllib
from pathlib import Path

from . import options, paths
from .proton import vbelow

DEFAULT_FILE = paths.PACKAGE / "profiles.default.toml"

# variables holding a list: profile items are merged into them, never replace
LIST_VARS = {"VKD3D_CONFIG": ",", "DXVK_CONFIG": ";", "WINEDLLOVERRIDES": ";"}

OPTIONS = ("performance", "session_log", "fps_log", "private_nvidia_cache")


def ensure_file():
    if not paths.PROFILES.exists():
        paths.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy(DEFAULT_FILE, paths.PROFILES)


def load(path=None):
    path = Path(path or paths.PROFILES)
    try:
        return tomllib.loads(path.read_text())
    except FileNotFoundError:
        return {}


def game(data, appid):
    return (data.get("games") or {}).get(str(appid))


def gpu_vendor():
    if Path("/sys/module/nvidia").exists():
        return "nvidia"
    if Path("/sys/module/amdgpu").exists():
        return "amd"
    return "other"


def rule_matches(rule, ctx):
    """All if_* tests must pass; an unknown test fails the rule (fail closed)."""
    for key, want in rule.items():
        if not key.startswith("if_"):
            continue
        if key in ("if_vkd3d_below", "if_dxvk_below", "if_vkd3d_at_least", "if_dxvk_at_least"):
            comp = "vkd3d" if "vkd3d" in key else "dxvk"
            have = ctx.get(comp)
            if not have:
                return False
            below = vbelow(have, want)
            if key.endswith("_below") != below:
                return False
        elif key == "if_gpu":
            if ctx.get("gpu") != want:
                return False
        elif key == "if_tool":
            if str(want).lower() not in str(ctx.get("tool") or "").lower():
                return False
        else:
            return False
    return True


def _merge_list(old, new, sep):
    items = [i for i in old.split(sep) if i]
    for i in new.split(sep):
        if i and i not in items:
            items.append(i)
    return sep.join(items)


def plan(data, appid, ctx):
    """Return (env, notes, opts) for a game launched with context ctx
    ({"gpu", "tool", "vkd3d", "dxvk", "proton"})."""
    defaults = {**{k: v for k, v in options.load().items() if k in options.GAME_OPTIONS},
                **(data.get("defaults") or {})}     # (Settings' options, then the file's [defaults])
    g = game(data, appid) or {}
    opts = {k: bool(g.get(k, defaults.get(k, False))) for k in OPTIONS}
    env, notes = {}, []

    def add(layer):
        for k, v in (layer or {}).items():
            v = str(v)
            if k in LIST_VARS and k in env:
                env[k] = _merge_list(env[k], v, LIST_VARS[k])
            else:
                env[k] = v

    add(defaults.get("env"))
    add(g.get("env"))
    for rule in g.get("rules") or []:
        why = rule.get("why", "rule")
        if rule_matches(rule, ctx):
            add(rule.get("env"))
            notes.append(f"applied: {why}")
        else:
            notes.append(f"not applied: {why}")
    return env, notes, opts


def apply_env(base, planned):
    """Overlay planned onto base (a copy). Values the user already set win;
    list variables get the planned items appended. Returns (env, applied, kept)."""
    env, applied, kept = dict(base), {}, {}
    for k, v in planned.items():
        if k in env:
            if k in LIST_VARS:
                merged = _merge_list(env[k], v, LIST_VARS[k])
                if merged != env[k]:
                    env[k] = applied[k] = merged
            elif env[k] != v:
                kept[k] = env[k]
        else:
            env[k] = applied[k] = v
    return env, applied, kept


def append_game_section(appid, name, env):
    """Add a minimal [games.ID] section (used by `adopt`); never rewrites the file."""
    ensure_file()
    pairs = ", ".join(f'{k} = "{v}"' for k, v in env.items()
                      if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) and '"' not in v)
    text = paths.PROFILES.read_text().rstrip("\n")
    text += f'\n\n[games.{appid}]\nname = "{name.replace(chr(34), "")}"\n'
    text += f"env = {{ {pairs} }}\n" if pairs else "env = {}\n"
    tomllib.loads(text)  # refuse to write something unreadable
    paths.PROFILES.write_text(text)
