"""What this machine has, and backwards-compatible feature queries backed by `atom.modules`.

`found()` probes hardware and installed software once per process.
Feature/module enablement (`auto | on | off`) is unified in `atom/modules.py`; `caps.feature()`
and `caps.report()` delegate to it so existing callers and `settings.json` `features.*` stay
100% compatible.

    caps.report()      what was found and what's on (rice.py doctor shows it)
"""
import functools
import glob
import importlib.util
import os
import shutil
from pathlib import Path

from . import util
from .util import HOME


def _bus_has(name, system=False):
    r = util.run("qdbus6", *(["--system"] if system else []), name, quiet=True, timeout=5)
    return r is not None and r.returncode == 0


@functools.cache
def found():
    """{capability: bool}, probed once per process."""
    return {
        "battery": any(Path(p, "type").read_text().strip() == "Battery"
                       for p in glob.glob("/sys/class/power_supply/*") if Path(p, "type").exists()),
        "asus_keyboard": _bus_has("xyz.ljones.Asusd", system=True),
        "razer": any(Path(p).read_text().strip().lower() == "1532" for p in glob.glob("/sys/bus/usb/devices/*/idVendor")),
        "krohnkite": (HOME / ".local/share/kwin/scripts/krohnkite").is_dir()
                     or Path("/usr/share/kwin/scripts/krohnkite").is_dir(),
        "colorizer": Path("/usr/share/plasma/plasmoids/luisbocanegra.panel.colorizer").is_dir()
                     or (HOME / ".local/share/plasma/plasmoids/luisbocanegra.panel.colorizer").is_dir(),
        "claude": bool(shutil.which("claude")) or (HOME / ".claude").is_dir(),
        "gemini": (HOME / ".t3/caches/antigravity.json").exists()
                  or (HOME / ".gemini").is_dir()
                  or bool(shutil.which("agy"))
                  or bool(shutil.which("gemini")),
        "nvidia": bool(shutil.which("nvidia-smi")),
        "arch": bool(shutil.which("pacman")) and bool(shutil.which("checkupdates")),
        "aur_helper": bool(shutil.which("paru") or shutil.which("yay")),
        "limine": bool(shutil.which("limine")),        # (/boot itself may be root-only)
        "plymouth": bool(shutil.which("plymouth-set-default-theme")),
        "plasma_login": Path("/etc/plasmalogin.conf").exists() or Path("/usr/lib/systemd/system/plasmalogin.service").exists(),
        "vscode": bool(shutil.which("code")),
        "zen": (HOME / ".local/share/zen").is_dir() or bool(shutil.which("zen-browser")),
        "uinput": os.access("/dev/uinput", os.W_OK) and importlib.util.find_spec("evdev") is not None,
        "steam": any((HOME / d / "steamapps").is_dir() for d in (".local/share/Steam", ".steam/steam")),
        "room_drivers": (HOME / ".config/atom-plasma/room.json").is_file(),
    }


# Legacy feature table kept for backwards compatibility with callers inspecting caps.FEATURES.
# Source of truth for module metadata, capabilities, tiers and enablement lives in atom/modules.py.
FEATURES = {
    "claude": (["claude"], "Clawd and Claude usage on the bar, desk and popups (Claude Code)"),
    "gemini": (["gemini"], "Gemini horizon usage meter and Antigravity gravity waves on the bar and popup"),
    "tiling": (["krohnkite"], "per-screen auto-tiling (Krohnkite), its bar toggle and Meta+Alt+T"),
    "islands": (["colorizer"], "the bar's glass islands (Panel Colorizer)"),
    "keyboard_lights": ([], "keyboard RGB in the screen's accents (ASUS laptops through asusd, Razer keyboards)"),
    "battery_saver": (["battery"], "the battery saver card on the launcher (laptops)"),
    "update_check": (["arch", "claude"], "the daily check for important updates (Arch/CachyOS + Claude Code)"),
    "boot_theme": (["limine", "plymouth"], "boot menu and splash theming (Limine + Plymouth)"),
    "login_theme": (["plasma_login"], "the login screen follows the theme (Plasma Login Manager)"),
    "gamekeeper": ([], "Game Keeper: a controller drives the desktop, Steam games stay tuned (Proton, shader caches)"),
    "tv_focus": ([], "single-TV display switch with EDID layout and window snapshot/restore"),
    "room": (["room_drivers"], "smart room lighting connector and UI shell (local drivers in ~/.config/atom-plasma/room.json)"),
}


def feature(name, cfg=None):
    """Is this feature/module on? Delegates to the unified registry in `atom.modules`."""
    from . import modules
    cfg = util.settings() if cfg is None else cfg
    if modules.get(name) is not None:
        return modules.is_enabled(name, cfg)
    # Fallback for any ad-hoc capability name not registered as a module
    want = str(((cfg.get("features") or {}).get(name, "auto"))).lower()
    if want in ("on", "true", "1"):
        return True
    if want in ("off", "false", "0"):
        return False
    needs, _ = FEATURES.get(name, ([], ""))
    return all(found().get(n) for n in needs)


def report(cfg=None):
    from . import modules
    cfg = util.settings() if cfg is None else cfg
    f = found()
    lines = ["found:    " + ", ".join(k for k, v in f.items() if v),
             "missing:  " + (", ".join(k for k, v in f.items() if not v) or "nothing")]
    for m in modules.discover():
        setting = modules.mode(m["id"], cfg)
        on = modules.is_enabled(m["id"], cfg)
        tag = f"[{m['tier']}]"
        lines.append(f"{'on ' if on else 'off'}  {m['id']:<16} {tag:<10} {m['subtitle']}"
                     + (f"  [set {setting}]" if setting != "auto" else ""))
    return "\n".join(lines)
