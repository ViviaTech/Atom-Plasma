"""Game Keeper's options: settings.json "gamekeeper" over these defaults.

The defaults suit anyone; what is specific to a setup is opt-in (off until switched on in Settings >
Atom > Game Keeper). Atom Settings (atombackend.cpp) shows the same keys with the same defaults: keep
them in step.
"""

import json

from . import paths

DEFAULTS = {
    # the watcher (gamekeeper check)
    "notify": True,             # desktop notifications for what it finds or does
    "driver_notice": True,      # say when the GPU driver changed (every shader cache starts over)
    "cache_watch": True,        # Steam's NVIDIA shader cache past 4 GiB: tell, and give handed-over games
                                # their own cache
    "proton_autoupdate": False,  # opt-in: keep "DW-Proton Latest" on the newest release (old one kept
                                 # as "DW-Proton Previous")
    "nvidia_cache_env": False,  # opt-in: a bigger NVIDIA shader cache that is never pruned
                                # (~/.config/environment.d/gaming.conf, from the next login)
    # games handed over to Game Keeper (each game's profile section may say otherwise)
    "performance": True,        # run under game-performance where it exists (CachyOS)
    "session_log": True,        # sample the GPU, CPU and shader compiling while playing
    "fps_log": False,           # opt-in: MangoHud fps log (its HUD drawn invisible)
}

GAME_OPTIONS = ("performance", "session_log", "fps_log")


def load():
    """{option: value}: the defaults with settings.json's "gamekeeper" over them."""
    try:
        user = json.loads(paths.SETTINGS.read_text()).get("gamekeeper") or {}
    except (OSError, ValueError, AttributeError):
        user = {}
    out = dict(DEFAULTS)
    for k, v in user.items() if isinstance(user, dict) else ():
        if k in DEFAULTS and isinstance(v, bool):
            out[k] = v
    return out
