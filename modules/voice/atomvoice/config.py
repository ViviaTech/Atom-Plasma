"""Where the voice agent keeps things, and its settings (settings.json modules.voice.config over module.json's
defaults, through Atom Plasma's own module registry)."""
import json
import os
import subprocess
from pathlib import Path

HOME = Path.home()
MODULE = Path(__file__).resolve().parent.parent                 # modules/voice
DATA = HOME / ".local/share/atom-plasma/voice"
MODELS = DATA / "models"
CONF = HOME / ".config/atom-plasma/voice"                       # persona.md, memory.md, the API key
STATE = HOME / ".local/state/rice/voice"                         # Claude Code jobs
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "atom-voice"
SETTINGS = HOME / ".config/atom-plasma/settings.json"
KEY_FILE = CONF / "anthropic-api-key.cred"

MODELS_IDS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5"}


def model_spec(name):
    return json.loads((MODULE / "models.json").read_text())[name]


def model_path(name):
    s = model_spec(name)
    return MODELS / (s["file"] if "file" in s else s["dir"])


def load():
    """The resolved settings (manifest defaults, then the user's)."""
    try:
        from atom import modules
        cfg = modules.module_config("voice")
    except Exception:
        cfg = {}
    defaults = {o["key"]: o.get("default") for o in json.loads((MODULE / "module.json").read_text())["config"]}
    return {**defaults, **cfg}


def settings_mtime():
    try:
        return SETTINGS.stat().st_mtime
    except OSError:
        return 0.0


def api_key():
    """The Anthropic API key saved with `atom-voice key` (decrypted by systemd-creds), else None: the SDK then
    falls back to ANTHROPIC_API_KEY or an `ant auth login` profile."""
    if not KEY_FILE.exists():
        return None
    r = subprocess.run(["systemd-creds", "--user", "decrypt", "--name=anthropic-api-key", str(KEY_FILE), "-"],
                       capture_output=True, timeout=15)
    if r.returncode != 0:
        raise RuntimeError("couldn't decrypt the saved API key (atom-voice key to save it again): "
                           + r.stderr.decode(errors="replace").strip())
    return r.stdout.decode().strip() or None


def persona_text(name):
    """The user's persona file (created from the module's on first use), with {name} filled in."""
    CONF.mkdir(parents=True, exist_ok=True)
    mine = CONF / "persona.md"
    if not mine.exists():
        mine.write_text((MODULE / "persona.md").read_text())
    return mine.read_text().replace("{name}", name)


def memory_text():
    p = CONF / "memory.md"
    return p.read_text() if p.exists() else ""


def remember(fact):
    import time
    CONF.mkdir(parents=True, exist_ok=True)
    with open(CONF / "memory.md", "a") as f:
        f.write(f"- {time.strftime('%Y-%m-%d')}: {fact.strip()}\n")
