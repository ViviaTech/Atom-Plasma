"""`rice.py install [--dry-run]`: put every piece of the rice where Plasma, KWin and systemd look for it,
from wherever this repo is cloned. Safe to run again (it only changes what differs) and never overwrites
something it didn't make (a file in the way is reported, not replaced).

  links      ~/.config/plasma-rice to the clone (when it's cloned elsewhere: units, widgets and shortcuts call
             that path), plasmoids/*, lnf/* and kwin/* into ~/.local/share (symlinks into the repo, so a git pull is
             the update), the user units in systemd/ into ~/.config/systemd/user
  units      enabled by feature/module: the display watcher always; native and optional module units when on
  plasmashell  its drop-in (the widgets read and write the rice's files with XMLHttpRequest)
  shortcuts  command launchers (Meta+Alt+N / B / Shift+N: next, previous, random wallpaper; Meta+Shift+W the
             Theme page; Meta+Alt+T tiling)
             and the Dolphin "Rice" menu for images; keys are only bound where nothing is bound yet
  cli        ~/.local/bin/atom linked to bin/atom (with rice.py kept as a backwards-compatible entrypoint);
             ~/.local/bin/gamekeeper to bin/gamekeeper (Steam launch options call it) and Game Keeper's
             path unit (it watches each Steam user's localconfig.vdf)
  modules    optional & user drop-in module plasmoids, QML modules, systemd units and `install` hooks
  checks     the commands and Python modules the rice needs

What needs root (login screen copier, the Razer udev rule, boot theming) is printed for the user to run.
`rice.py doctor` checks the result.
"""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess

from . import caps, kde, kwin, modules, util
from .util import HOME, ROOT

APPS = HOME / ".local/share/applications"
SERVICEMENUS = HOME / ".local/share/kio/servicemenus"
UNITS = HOME / ".config/systemd/user"
DROPIN = UNITS / "plasma-plasmashell.service.d/rice.conf"
KSPLASH_DROPIN = UNITS / "plasma-ksplash.service.d/rice.conf"
CANONICAL = HOME / ".config/plasma-rice"            # where units, shortcuts and widgets find the rice

NEEDS_CMDS = ["python3", "qdbus6", "kscreen-doctor", "kwriteconfig6", "kreadconfig6", "magick", "notify-send",
              "udevadm", "plasmashell"]
NEEDS_PY = ["PIL", "numpy", "dbus", "gi", "evdev"]

# command launchers: id -> (name, icon, command after the repo path, default keys)
LAUNCHERS = {
    "net.local.rice-wall-next": ("Next wallpaper", "go-next", "rice.py next --screen focused", "Meta+Alt+N"),
    "net.local.rice-wall-prev": ("Previous wallpaper", "go-previous", "rice.py prev --screen focused", "Meta+Alt+B"),
    # (not Meta+Alt+R: Spectacle's screen recording has it by default)
    "net.local.rice-wall-random": ("Random wallpaper", "media-playlist-shuffle", "rice.py random --screen focused",
                                   "Meta+Alt+Shift+N"),
    "net.local.rice-wallpapers": ("Wallpapers", "preferences-desktop-wallpaper", "bin/wallpapers.sh", "Meta+Shift+W"),
    "net.local.rice-tiling": ("Toggle auto-tiling", "view-grid", "bin/tiling.sh", "Meta+Alt+T"),
}

DROPIN_TEXT = """# Atom Desktop: the rice widgets read their palette files with QML's XMLHttpRequest instead of spawning a
# process per read (qml/Rice/RicePalette.qml), and pass a command's changing arguments in a file
# (qml/Rice/RiceShell.qml exec(), in $XDG_RUNTIME_DIR). The shell's QML (qml/Atom, imported by URI so every
# widget shares one Atom.Shell) and its native part (Atom.Native, built per user) are found through
# QML_IMPORT_PATH.
# QSG_ATLAS_*: Qt gives every window its own texture atlas, as big as the window rounded up to a power of two
# (64 MB for a 4K screen, in video memory and again in RAM), and the shell has many windows. At 512x512 images
# up to 256 px still share it. Apps started from the shell inherit these two; they only matter to Qt Quick.
# MALLOC_ARENA_MAX is for plasmashell alone: Atom.Native takes it (marked by ATOM_MALLOC) back out of the
# environment as soon as it loads (pkg/atom-native/src/lean.cpp), so apps started from the shell don't get it.
[Service]
Environment=QML_XHR_ALLOW_FILE_READ=1
Environment=QML_XHR_ALLOW_FILE_WRITE=1
Environment=QML_IMPORT_PATH=%h/.config/plasma-rice/qml:%h/.local/lib/qt6/qml
Environment=QSG_ATLAS_WIDTH=512
Environment=QSG_ATLAS_HEIGHT=512
Environment=MALLOC_ARENA_MAX=2
Environment=ATOM_MALLOC=1
"""
KSPLASH_DROPIN_TEXT = """# Atom Desktop: KSplash reads this screen's palette and pre-blurred backdrop (_glassFull) with QML's
# XMLHttpRequest instead of falling back to cat subprocesses at login.
[Service]
Environment=QML_XHR_ALLOW_FILE_READ=1
"""
NATIVE = HOME / ".local/lib/qt6/qml/Atom/Native"     # pkg/atom-native/build.sh puts it there

# the programs that lived at the repo's root before bin/ (2026-11-15): what may still call them there
MOVED_TO_BIN = ("agenda.py", "apps.py", "battery-saver.py", "boot.py",
                "displayd.py", "kwin-run.py", "layout.py", "rgb.py", "run-argv.py", "servicemenu.sh", "tiling.sh",
                "tokens.py", "wallhaven.py", "wallpapers.sh", "weather.py")
# where a user's own setup may call them (the installer's own files it simply rewrites)
CALLERS = [".zshrc", ".bashrc", ".profile", ".config/fish/config.fish", ".config/autostart/*.desktop",
           ".local/share/applications/*.desktop", ".local/share/kio/servicemenus/*.desktop", ".claude/settings.json"]


def old_paths():
    """[(file, line number, line)] of the user's files that still call a script at the root, not in bin/."""
    import re
    pat = re.compile(r"plasma-rice/(" + "|".join(re.escape(n) for n in MOVED_TO_BIN) + r")\b")
    out = []
    for glob in CALLERS:
        for f in sorted(HOME.glob(glob)):
            try:
                lines = f.read_text().splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            out += [(f, i + 1, line.strip()) for i, line in enumerate(lines) if pat.search(line)]
    return out


def native_stale():
    """Atom.Native is missing, or older than its sources (a pull brought new C++: the QML that uses it won't
    load until it's rebuilt)."""
    lib = NATIVE / "libatomnative.so"
    if not (NATIVE / "qmldir").exists() or not lib.exists():
        return True
    src = ROOT / "pkg/atom-native"
    newest = max(f.stat().st_mtime for f in [src / "CMakeLists.txt", *(src / "src").iterdir()] if f.is_file())
    return newest > lib.stat().st_mtime


PAD_IM = HOME / ".local/bin/atom-pad-im"
ATOM_BIN = HOME / ".local/bin/atom"
SETTINGS_BIN = HOME / ".local/bin/atom-settings"
SETTINGS_WRAPPER = HOME / ".local/bin/systemsettings"
TV_FOCUS_BIN = HOME / ".local/bin/tv-focus"
GAMEKEEPER_BIN = HOME / ".local/bin/gamekeeper"
GAMEKEEPER_PATH_UNIT = "atom-plasma-gamekeeper-steam.path"


def gamekeeper_path_unit():
    """Game Keeper's path unit: Steam rewrites localconfig.vdf when it exits, and launch-option changes queued
    while it ran (`gamekeeper adopt`) go in then. One PathChanged per Steam user; None without Steam."""
    files = sorted(f for d in (".local/share/Steam", ".steam/steam")
                   for f in (HOME / d).glob("userdata/*/config/localconfig.vdf"))
    seen, lines = set(), []
    for f in files:
        real = f.resolve()
        if real not in seen:
            seen.add(real)
            lines.append(f"PathChanged={real}")
    if not lines:
        return None
    return ("# Atom: Game Keeper applies queued launch-option changes once Steam closes (written by rice.py install).\n"
            "[Unit]\nDescription=Game Keeper: apply queued launch-option changes once Steam closes\n\n"
            "[Path]\n" + "\n".join(lines) + "\nUnit=atom-plasma-gamekeeper-pending.service\n\n"
            "[Install]\nWantedBy=default.target\n")


def pad_im_stale():
    """Atom Pad's input method (the controller's keyboard types any character through it) is missing or older
    than its source."""
    src = ROOT / "pkg/atom-pad-im"
    if not PAD_IM.exists():
        return True
    return max(f.stat().st_mtime for f in (src / "atom-pad-im.c", src / "build.sh")) > PAD_IM.stat().st_mtime


def settings_stale():
    """Atom Settings is missing or older than its C++ sources."""
    src = ROOT / "pkg/atom-settings"
    if not (src / "CMakeLists.txt").exists():
        return False
    if not SETTINGS_BIN.exists():
        return True
    files = [src / "CMakeLists.txt", src / "build.sh"]
    src_dir = src / "src"
    if src_dir.is_dir():
        files += [f for f in src_dir.iterdir() if f.is_file()]
    newest = max(f.stat().st_mtime for f in files if f.is_file())
    return newest > SETTINGS_BIN.stat().st_mtime


class Plan:
    def __init__(self, dry):
        self.dry, self.done, self.blocked = dry, [], []

    def link(self, link, target):
        try:
            if link.resolve(strict=True) == target.resolve():
                return
        except OSError:
            pass
        if link.exists() and not link.is_symlink():
            self.blocked.append(f"{link} is in the way (a real file or folder, not ours)")
            return
        self.done.append(f"link {link} -> {target}")
        if not self.dry:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.unlink(missing_ok=True)
            link.symlink_to(target)

    def write(self, path, text, ours_marker=None):
        try:
            cur = path.read_text()
        except OSError:
            cur = None
        if cur == text:
            return
        marks = (ours_marker,) if isinstance(ours_marker, str) else ours_marker or ()
        if cur is not None and marks and not any(m in cur for m in marks):   # (a tuple: older names count too)
            self.blocked.append(f"{path} exists and isn't ours")
            return
        self.done.append(f"write {path}")
        if not self.dry:
            util.write_if_changed(path, text)

    def run(self, *cmd):
        self.done.append("run " + " ".join(cmd))
        if not self.dry:
            util.run(*cmd)

    def unlink_stale(self, directory, inside_root):
        if not directory.is_dir():
            return
        roots = {inside_root.resolve()}
        if CANONICAL != ROOT:
            try:
                rel = inside_root.relative_to(ROOT)
                canon = CANONICAL / rel
                roots.add(canon)
                if canon.exists():
                    roots.add(canon.resolve())
            except ValueError:
                pass
        for entry in sorted(directory.iterdir()):
            if not entry.is_symlink() or entry.exists():
                continue
            try:
                raw_target = entry.readlink()
            except OSError:
                continue
            if not raw_target.is_absolute():
                raw_target = entry.parent / raw_target
            norm = Path(os.path.normpath(str(raw_target)))
            parent_resolved = None
            try:
                if norm.parent.exists():
                    parent_resolved = norm.parent.resolve()
            except OSError:
                pass
            if any(r == parent_resolved or r == norm or r in norm.parents for r in roots):
                self.done.append(f"unlink stale {entry}")
                if not self.dry:
                    entry.unlink(missing_ok=True)


def launcher(name, icon, command):
    return ("[Desktop Entry]\nType=Application\n"
            f"Name={name}\nExec={ROOT / command}\nIcon={icon}\nNoDisplay=true\n"
            "X-KDE-GlobalAccel-CommandShortcut=true\nX-AtomPlasma=true\n")


def systemsettings_desktop():
    """User-level desktop entry masking KDE's System Settings with Atom Settings (`~/.local/bin/systemsettings`)."""
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Settings\n"
            "GenericName=System Settings\n"
            "Comment=Atom Settings — system and desktop configuration\n"
            f"Exec={SETTINGS_WRAPPER}\n"
            "Icon=preferences-system\n"
            "Categories=Qt;KDE;Settings;\n"
            "SingleMainWindow=true\n"
            "StartupNotify=true\n"
            "OnlyShowIn=KDE;\n"
            "X-KDE-Shortcuts=Tools,Meta+I\n"
            "Actions=kcm-users;kcm-screenlocker;kcm-powerdevilprofilesconfig;kcm-kscreen;\n"
            "X-AtomPlasma=true\n\n"
            "[Desktop Action kcm-users]\n"
            "Name=Users\n"
            "Icon=preferences-desktop-user\n"
            f"Exec={SETTINGS_WRAPPER} kcm_users\n\n"
            "[Desktop Action kcm-screenlocker]\n"
            "Name=Screen Locking\n"
            "Icon=preferences-desktop-user-password\n"
            f"Exec={SETTINGS_WRAPPER} kcm_screenlocker\n\n"
            "[Desktop Action kcm-powerdevilprofilesconfig]\n"
            "Name=Power Management\n"
            "Icon=preferences-system-power-management\n"
            f"Exec={SETTINGS_WRAPPER} kcm_powerdevilprofilesconfig\n\n"
            "[Desktop Action kcm-kscreen]\n"
            "Name=Display Configuration\n"
            "Icon=preferences-desktop-display-randr\n"
            f"Exec={SETTINGS_WRAPPER} kcm_kscreen\n")


def servicemenu():
    menu = ROOT / "bin/servicemenu.sh"
    return ("[Desktop Entry]\nType=Service\nMimeType=image/jpeg;image/png;image/webp;\nActions=here;all;add;\n"
            "X-KDE-Submenu=Rice\nIcon=preferences-desktop-wallpaper\nX-AtomPlasma=true\n\n"
            "[Desktop Action here]\nName=Wallpaper for this screen (re-theme)\nIcon=preferences-desktop-wallpaper\n"
            f"Exec={menu} here %f\n\n"
            "[Desktop Action all]\nName=Wallpaper for all screens (re-theme)\nIcon=preferences-desktop-display\n"
            f"Exec={menu} all %f\n\n"
            "[Desktop Action add]\nName=Add to wallpaper collection\nIcon=list-add\n"
            f"Exec={menu} add %F\n")


def missing():
    cmds = [c for c in NEEDS_CMDS if not shutil.which(c)]
    mods = [m for m in NEEDS_PY if importlib.util.find_spec(m) is None]
    return cmds, mods


def install(dry=False):
    p = Plan(dry)
    cfg = util.settings()
    # the units and the widgets call ~/.config/plasma-rice/...: a clone kept elsewhere is reached through it
    if ROOT != CANONICAL:
        p.link(CANONICAL, ROOT)
    core_plasmoids = ROOT / "plasmoids"
    qml_user = HOME / ".local/lib/qt6/qml"
    p.unlink_stale(HOME / ".local/share/plasma/plasmoids", core_plasmoids)
    p.unlink_stale(HOME / ".local/share/plasma/plasmoids", ROOT / "modules")
    p.unlink_stale(qml_user, ROOT / "modules")
    p.unlink_stale(UNITS, ROOT / "systemd")
    p.unlink_stale(UNITS, ROOT / "modules")
    for d in sorted(x for x in core_plasmoids.iterdir() if x.is_dir()):
        p.link(HOME / ".local/share/plasma/plasmoids" / d.name, d)
    # optional & user drop-in module plasmoids, QML modules and systemd units
    for m in modules.discover():
        if m["plasmoid"] and m["plasmoid_path"]:
            mp = Path(m["plasmoid_path"])
            if not mp.is_relative_to(core_plasmoids):
                p.link(HOME / ".local/share/plasma/plasmoids" / m["plasmoid"], mp)
        for q in m.get("qml_paths") or ():
            qp = Path(q)
            p.link(qml_user / qp.name, qp)
        for u in m["systemd_paths"]:
            up = Path(u)
            p.link(UNITS / up.name, up)
    core_lnf = ROOT / "lnf"
    p.unlink_stale(HOME / ".local/share/plasma/look-and-feel", core_lnf)
    for d in sorted(x for x in core_lnf.iterdir() if x.is_dir()):
        p.link(HOME / ".local/share/plasma/look-and-feel" / d.name, d)
    for src, link in kwin.packages():         # effects and scripts, each where KWin looks for it
        p.link(link, src)
    for f in sorted((ROOT / "systemd").glob("*.service")) + sorted((ROOT / "systemd").glob("*.timer")):
        p.link(UNITS / f.name, f)
    p.write(DROPIN, DROPIN_TEXT, ours_marker=("Atom Desktop", "Atom Plasma"))
    p.write(KSPLASH_DROPIN, KSPLASH_DROPIN_TEXT, ours_marker=("Atom Desktop", "Atom Plasma"))
    rebuilt_native = False
    if native_stale():                  # (missing, or a pull brought new sources)
        p.run(str(ROOT / "pkg/atom-native/build.sh"))
        rebuilt_native = True
    if kwin.scripts_need_reload(force=rebuilt_native):
        p.done.append("reload KWin scripts")
        if not dry:
            kwin.start_scripts(reload=True)
    if caps.feature("gamekeeper", cfg) and caps.found().get("uinput") and pad_im_stale():     # (also sets it as KWin's input method, if none is)
        p.run(str(ROOT / "pkg/atom-pad-im/build.sh"))
    if settings_stale():                # Atom Settings C++ host
        p.run(str(ROOT / "pkg/atom-settings/build.sh"))
    if (ROOT / "bin/atom").exists():
        p.link(ATOM_BIN, ROOT / "bin/atom")
    if (ROOT / "bin/systemsettings").exists():
        p.link(SETTINGS_WRAPPER, ROOT / "bin/systemsettings")
        p.write(APPS / "systemsettings.desktop", systemsettings_desktop(), ours_marker="X-AtomPlasma")
    if (ROOT / "bin/tv-focus.py").exists():
        p.link(TV_FOCUS_BIN, ROOT / "bin/tv-focus.py")
    p.link(GAMEKEEPER_BIN, ROOT / "bin/gamekeeper")
    unit = gamekeeper_path_unit()
    if unit:
        p.write(UNITS / GAMEKEEPER_PATH_UNIT, unit, ours_marker="Game Keeper")
    for i, (name, icon, cmd, _) in LAUNCHERS.items():
        p.write(APPS / f"{i}.desktop", launcher(name, icon, cmd), ours_marker="X-AtomPlasma")
    p.write(SERVICEMENUS / "rice.desktop", servicemenu(), ours_marker="X-AtomPlasma")
    hook_notes, hook_rewritten = modules.run_install_hooks(p, cfg)

    # keys, only where none is bound (kglobalaccel reads them at the next login)
    have = kde.kde_read(HOME / ".config/kglobalshortcutsrc")
    for i, (_, _, _, keys) in LAUNCHERS.items():
        if not have.get(("services", f"{i}.desktop"), {}).get("_launch"):
            p.run("kwriteconfig6", "--file", "kglobalshortcutsrc", "--group", "services", "--group", f"{i}.desktop",
                  "--key", "_launch", keys)

    want = ["atom-plasma-displayd.service"]
    if (ROOT / ".git").exists():
        want.append("atom-plasma-updater.timer")              # Atom Manager's daily look for releases
    for u in modules.module_units(cfg):
        if u not in want:
            want.append(u)
    # KRunner is replaced by the launcher's search (Atom.Native's KRunner holds its place on the bus, so its
    # shortcut and typing on the desktop open the finder): its own daemon must never start
    r = util.run("systemctl", "--user", "is-enabled", "plasma-krunner.service", quiet=True)
    if r is None or r.stdout.strip() != "masked":
        p.run("systemctl", "--user", "mask", "--now", "plasma-krunner.service")
    if not dry and p.done:
        util.run("systemctl", "--user", "daemon-reload")
    for u in want:
        r = util.run("systemctl", "--user", "is-enabled", u, quiet=True)
        if r is None or r.stdout.strip() != "enabled":
            p.run("systemctl", "--user", "enable", "--now", u)

    if not dry and (SERVICEMENUS / "rice.desktop").exists():
        (SERVICEMENUS / "rice.desktop").chmod(0o755)        # Dolphin only runs executable service menus
        (ROOT / "bin/servicemenu.sh").chmod(0o755)
    if not dry and (ROOT / "bin/atom").exists():
        (ROOT / "bin/atom").chmod(0o755)
    if not dry and (ROOT / "bin/systemsettings").exists():
        (ROOT / "bin/systemsettings").chmod(0o755)
    if not dry and (ROOT / "bin/tv-focus.py").exists():
        (ROOT / "bin/tv-focus.py").chmod(0o755)

    cmds, mods = missing()
    out = [("would " if dry else "") + x for x in p.done] or ["everything was in place"]
    out += [f"skipped: {b}" for b in p.blocked]
    out += hook_notes
    rewritten = {APPS / f"{i}.desktop" for i in LAUNCHERS} | {APPS / "systemsettings.desktop", SERVICEMENUS / "rice.desktop"} | hook_rewritten
    for f, n, line in old_paths():
        if not (dry and f in rewritten):     # (a dry run hasn't rewritten its own files yet)
            out.append(f"still calls a script's old place (it's in bin/ now): {f}:{n}: {line}")
    if cmds or mods:
        out.append("missing: " + ", ".join(cmds + [f"python module {m}" for m in mods]))
    out.append("")
    out.append("needs root (run these yourself, once):")
    if caps.feature("login_theme", cfg):
        out.append(f"  {ROOT / 'bin/boot.py'} login        # the login screen follows the theme")
    if caps.found()["razer"]:
        out.append(f"  {ROOT / 'bin/rgb.py'} status        # prints the Razer udev rule to install, if it's missing")
    if caps.feature("boot_theme", cfg):
        out.append(f"  {ROOT / 'bin/boot.py'} plymouth / limine   # boot splash and menu (optional)")
    out.append("then: log out and in once (plasmashell's environment, shortcuts), and run rice.py setup + rice.py random")
    return "\n".join(out)
