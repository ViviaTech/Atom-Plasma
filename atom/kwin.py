"""KWin: the window border colours that follow each screen's palette (apply_kwin, on every re-theme), and
the rest of the window chrome, set once by setup_chrome() (`rice.py setup`): those aren't palette-driven,
so a change made in System Settings stays changed until setup runs again."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from . import kde, palette, tokens, util
from .util import HOME, ROOT, STATE

KWIN_EFFECTS = {   # effect id -> on; rice_* live in plasma-rice/kwin (setup_chrome links them for KWin)
    "rice_window": True,            # open/close: fade + small scale (replaces glide / scale)
    "rice_popups": True,            # menus, tooltips: fade + short slide (replaces fadingpopups)
    "kwin6_effect_glide": False, "scale": False, "fadingpopups": False,
    # rounded corners + window border: the local build (pkg/kwin-effect-rounded-corners-rice) that
    # colours each window's border from its own screen's palette, under its own id
    "kwin4_effect_shapecorners": False, "kwin4_effect_shapecorners_rice": True,
}
# KWin scripts of the rice (plasma-rice/kwin, by id) -> on. rice_islands: the bar's islands on one screen at a time
KWIN_SCRIPTS = {"rice_islands": True}
CORNERS = "kwin4_effect_shapecorners_rice"
BLUR_CLASSES = ["zen", "dolphin", "Alacritty"]   # force-blurred: these don't ask for blur KWin 6.7 understands
FX = "org.kde.kwin.Effects"


def packages():
    """The rice's KWin packages (plasma-rice/kwin/*) and where KWin looks for each: effects or scripts, by
    the package's own KPackageStructure."""
    out = []
    for src in sorted(x for x in (ROOT / "kwin").iterdir() if x.is_dir()):
        kind = (util.load_json(src / "metadata.json") or {}).get("KPackageStructure", "KWin/Effect")
        out.append((src, HOME / ".local/share/kwin" / ("scripts" if kind == "KWin/Script" else "effects") / src.name))
    return out


def _stage_root():
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return Path(base) / "atom-kwin"


def _script_digest(pkg_dir):
    """Short content hash of a KWin script package's contents/ tree."""
    contents = pkg_dir / "contents"
    h = hashlib.sha256()
    if contents.is_dir():
        for f in sorted(p for p in contents.rglob("*") if p.is_file()):
            h.update(f.relative_to(contents).as_posix().encode())
            h.update(b"\0")
            h.update(f.read_bytes())
            h.update(b"\0")
    return h.hexdigest()[:12]


def _stage_script(name):
    """Copy kwin/<name>/contents into a content-hashed directory under $XDG_RUNTIME_DIR/atom-kwin/.
    KWin's shared QQmlEngine caches compiled DeclarativeScript components by file URL for the lifetime
    of kwin_wayland, so unloading and calling Scripting.start() on the same ~/.local/share/kwin/scripts/
    path keeps executing the old QML in memory. Staging under a content-hashed directory gives KWin a new
    URL whenever the script changes while keeping `main.qml`'s basename and any sibling files intact."""
    pkg_dir = ROOT / "kwin" / name
    meta = util.load_json(pkg_dir / "metadata.json") or {}
    api = str(meta.get("X-Plasma-API") or "")
    main_rel = str(meta.get("X-Plasma-MainScript") or ("ui/main.qml" if api == "declarativescript" else "code/main.js"))
    contents = pkg_dir / "contents"
    if not (contents / main_rel).is_file():
        return None, api
    digest = _script_digest(pkg_dir)
    root = _stage_root()
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{name}-{digest}"
    if not (target / main_rel).is_file():
        tmp = root / f".{name}-{digest}.{os.getpid()}"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(contents, tmp)
        try:
            tmp.rename(target)
        except OSError:
            shutil.rmtree(tmp, ignore_errors=True)
    for old in root.glob(f"{name}-*"):
        if old != target:
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
            else:
                old.unlink(missing_ok=True)
    return target / main_rel, api


def islands_connected():
    """Does KWin's rice_islands script reach plasmashell's /Atom Bus?
    True: Bus 'bar' holds a screen report; False: /Atom answered 'null' (stale or disconnected script);
    None: plasmashell /Atom isn't reachable (headless/CI or plasmashell stopped)."""
    r = util.run("qdbus6", "org.kde.plasmashell", "/Atom", "org.viviatech.Atom.Peek", "bar", quiet=True)
    if r is None or r.returncode != 0:
        return None
    try:
        data = json.loads(r.stdout.strip() or "null")
    except ValueError:
        return False
    return isinstance(data, dict) and "screen" in data


def _kwin_started_at():
    """Epoch seconds when plasma-kwin_wayland.service started (None when unavailable)."""
    r = util.run("systemctl", "--user", "show", "-p", "MainPID", "--value",
                 "plasma-kwin_wayland.service", quiet=True)
    if r is None or r.returncode != 0:
        return None
    try:
        pid = int(r.stdout.strip())
        return Path(f"/proc/{pid}").stat().st_mtime if pid > 0 else None
    except (ValueError, OSError):
        return None


def scripts_need_reload(force=False):
    """True when KWin is running one of our enabled scripts and it is out of date or disconnected from
    plasmashell (so `rice.py install` should reload it)."""
    loaded = []
    for name, on in KWIN_SCRIPTS.items():
        if not on:
            continue
        r = util.run("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.isScriptLoaded", name, quiet=True)
        if r is not None and r.returncode == 0 and r.stdout.strip() == "true":
            loaded.append(name)
    if not loaded:
        return False
    if force:
        return True
    if "rice_islands" in loaded and islands_connected() is False:
        return True
    kwin_at = _kwin_started_at()
    stage = _stage_root()
    for name in loaded:
        pkg_dir = ROOT / "kwin" / name
        contents = pkg_dir / "contents"
        if not contents.is_dir():
            continue
        digest = _script_digest(pkg_dir)
        staged = stage / f"{name}-{digest}"
        if staged.is_dir():
            continue
        if stage.is_dir() and any(stage.glob(f"{name}-*")):
            return True
        if kwin_at is not None:
            newest = max((f.stat().st_mtime for f in contents.rglob("*") if f.is_file()), default=0.0)
            if newest > kwin_at:
                return True
    return False


def start_scripts(reload=False):
    """The rice's KWin scripts switched on (or off) in kwinrc, then loaded.
    With reload=True, enabled scripts are unloaded and loaded from a content-hashed staged path so KWin's
    QQmlEngine component cache never keeps running an older version in memory, then started via
    Scripting.start (which calls run() in-process without racing unloadScript's deleteLater())."""
    kde.kde_set("kwinrc", {"Plugins": {f"{s}Enabled": on for s, on in KWIN_SCRIPTS.items()}})
    for s, on in KWIN_SCRIPTS.items():
        if not on:
            util.run("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.unloadScript", s, quiet=True)
        elif reload:
            util.run("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.unloadScript", s, quiet=True)
            staged, api = _stage_script(s)
            if staged:
                method = "loadDeclarativeScript" if api == "declarativescript" else "loadScript"
                util.run("qdbus6", "org.kde.KWin", "/Scripting", f"org.kde.kwin.Scripting.{method}",
                         str(staged), s, quiet=True)
    util.run("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.start", quiet=True)


def effects(method, *args):
    return util.run("qdbus6", "org.kde.KWin", "/Effects", f"{FX}.{method}", *args)


def apply_kwin(p):
    """The active window's gradient border (primary -> tertiary, HyDE style), in the palette of the screen
    the window is on ([Round-Corners][Output <name>], read by the patched local build; `p`, the theme's
    palette, is the fallback)."""
    c = palette.rgb_csv
    corners = kde.kde_set("kwinrc", {"Round-Corners": {
        "OutlineColor": c(p["primary"]), "OutlineColor2": c(p["tertiary"]),
        "InactiveOutlineColor": c(p["outline_variant"]), "InactiveOutlineColor2": c(p["outline_variant"])}})
    for f in sorted(STATE.glob("palette-*.json")):
        sp = util.load_json(f)
        if not sp:
            continue
        corners |= kde.kde_set("kwinrc", {("Round-Corners", f"Output {f.stem.removeprefix('palette-')}"): {
            "OutlineColor": c(sp["primary"]), "OutlineColor2": c(sp["tertiary"]),
            "InactiveOutlineColor": c(sp["outline_variant"])}})
    if corners:
        effects("reconfigureEffect", CORNERS)


def setup_chrome():
    """Window chrome, once. ShapeCorners clips every window to the windows radius (tokens md); Klassy draws
    the titlebar and a neutral shadow with the same round corner (a squircle clip would leave Klassy's
    round shadow peeking out at the corners; a tinted shadow can't follow the screen). The rice's window
    motion effects on, the blur settings, and the rice effects linked where KWin finds them."""
    r = tokens.TOKENS["radius"]["md"]
    corners = kde.kde_set("kwinrc", {"Round-Corners": {
        "Size": r, "InactiveCornerRadius": r, "UseSquircleShape": False, "UseNativeDecorationShadows": True}})
    blur = kde.kde_set("kwinrc", {"Effect-better-blur-dx": {"BlurStrength": 8, "WindowClasses": "\n".join(BLUR_CLASSES)}})
    deco = kde.kde_set("kwinrc", {"org.kde.kdecoration2": {"ButtonsOnLeft": "M", "ButtonsOnRight": "IAX"}})
    deco |= kde.kde_set("klassy/klassyrc", {
        "Windeco": {"WindowCornerRadius": r},
        "ShadowStyle": {"ShadowSizeActive": "ShadowLarge", "ShadowStrengthActive": 230,
                        "ShadowColorActive": "0,0,0",
                        "ShadowSizeInactive": "ShadowMedium", "ShadowStrengthInactive": 150,
                        "ShadowColorInactive": "0,0,0"}})
    kde.kde_set("kwinrc", {"Plugins": {f"{e}Enabled": on for e, on in KWIN_EFFECTS.items()}})
    if corners:
        effects("reconfigureEffect", CORNERS)
    if blur:
        effects("reconfigureEffect", "better_blur_dx")
    if deco:    # decorations only re-read their settings on a KWin reconfigure (scripts stay as they are)
        util.run("qdbus6", "org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure")
    for src, link in packages():
        if link.is_symlink() or link.exists():
            continue
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(src)
    start_scripts(reload=True)
    loaded = set(effects("loadedEffects").stdout.split())
    for e, on in KWIN_EFFECTS.items():
        if on != (e in loaded):
            effects("loadEffect" if on else "unloadEffect", e)
