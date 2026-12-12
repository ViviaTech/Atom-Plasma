"""Paths, state file, log and notifications. GK_HOME / GK_STEAM_ROOT / GK_NO_NOTIFY: the tests' throwaway home."""

import fcntl
import json
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

HOME = Path(os.environ.get("GK_HOME") or str(Path.home()))      # (empty = unset)


def _xdg(var, default):
    if os.environ.get("GK_HOME"):
        return HOME / default
    return Path(os.environ.get(var) or HOME / default)


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "atom-plasma"
STATE_DIR = _xdg("XDG_STATE_HOME", ".local/state") / "rice/gamekeeper"
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache") / "rice/gamekeeper"
PROFILES = CONFIG_DIR / "gamekeeper.toml"
SETTINGS = CONFIG_DIR / "settings.json"
STATE = STATE_DIR / "state.json"
LOG = STATE_DIR / "gamekeeper.log"
SESSIONS = STATE_DIR / "sessions"
FPS_LOGS = STATE_DIR / "fps"
ENV_FILE = HOME / ".config/environment.d/gaming.conf"
NVIDIA_HOME_CACHE = HOME / ".cache/nvidia"
MANGOHUD_CONF = HOME / ".config/MangoHud/MangoHud.conf"
PACKAGE = Path(__file__).resolve().parent
BIN = PACKAGE.parent.parent / "bin/gamekeeper"     # (the repo's; Steam launch options use ~/.local/bin's link)


def steam_root():
    env = os.environ.get("GK_STEAM_ROOT")
    if env:
        return Path(env)
    for p in (HOME / ".local/share/Steam", HOME / ".steam/steam"):
        if (p / "steamapps").is_dir():
            return p
    return HOME / ".local/share/Steam"


def load_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(st):
    write_json(STATE, st)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def log(msg):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            os.replace(LOG, LOG.with_suffix(".log.1"))
        with LOG.open("a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def notify(title, body, urgency="normal"):
    """Desktop notification; never raises."""
    log(f"notify: {title}: {body}")
    if os.environ.get("GK_NO_NOTIFY"):
        return
    try:
        subprocess.run(
            ["notify-send", "-a", "Game Keeper", "-i", "applications-games",
             "-u", urgency, title, body],
            timeout=10, check=False,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


@contextmanager
def lock(name="check"):
    """Exclusive non-blocking lock; yields False if another run holds it."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    f = open(STATE_DIR / f".{name}.lock", "w")
    try:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        f.close()


def human_bytes(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"
