#!/usr/bin/env python3
"""Atom Desktop: set a wallpaper and re-theme the desktop from it.

    rice.py <image>          set a specific image
    rice.py next|prev        step through the wallpaper collection (settings wallpaper_dir)
    rice.py random           pick a random one
    rice.py restore          re-apply the current wallpaper's theme
    rice.py screens-changed  after screens are plugged in, out or moved (atom-displayd runs it): every screen
                             gets the whole rice (wallpaper, desk, bar, tiling, palette; atom/reconcile.py)
    rice.py setup            the one-shot settings that don't follow the wallpaper (window chrome, Dolphin,
                             Darkly): run once, and again only to put them back
    rice.py thumbs           (re)build picker thumbnails
    rice.py walls            the picker's list: wallpaper file names, one per line (thumbnails built)
    rice.py bar style solid|satin|aurora|matte|clear|liquid|none
                             the bar's islands: Solid, Satin (textured solid), Aurora (palette mesh), Sanded
                             glass (matte), Blur (clear), Liquid glass or Clear (none)
    rice.py backdrop solid|satin|aurora|matte|clear|liquid|none
                             the backdrop of the launcher and the power page: Solid, Satin, Aurora, Sanded
                             glass (matte), Blur (clear), Liquid glass or Clear (none)
                             (legacy `noise` and `rice.py blur` still work); settings backdrop.style
    rice.py selector [NAME]  the focus's highlight (launcher pages, Atom Settings): fade (default; lands in place) or
                             glide (travels), or a style of yours in ~/.config/atom-plasma/selectors/<id>; no
                             NAME lists them (* = in use); settings selector.style
    rice.py launcher size F  the launcher's own size, apart from the taskbar's (ui): 1 = each screen's standard
                             size (how big a pixel looks from where you sit); settings launcher.size
    rice.py launcher style NAME   which launcher opens: simplified (rows under a hero) or atom (the apps as an
                             atom); any folder of the launcher's ui/styles/ with a Stage.qml is a style; settings
                             launcher.style, applied at the next opening
    rice.py top size F       the top bar's own size (Glimpse's band), apart from the taskbar's: 1 = each
                             screen's standard size; settings top.size, applied live
    rice.py walls-index      every wallpaper as the theme engine sees it (mood, hue, the palette it would make), for
                             Atom's Theme page: ~/.cache/rice/walls-index.json, only new or changed files analysed
    rice.py launcher-data    the launcher's own data (~/.cache/rice/launcher.json): Steam's art for the
                             installed games, when each app was last used and how much (atom/home.py)
    rice.py check FILE...    can these be wallpapers (format and readable)? names the ones that can't
    rice.py wallpaper-dir    where the collection is
    rice.py page             everything the Theme page shows, as one JSON (wallpapers, screens, themes)
    rice.py screens          JSON list of screens and their wallpapers (for the picker)
    rice.py install [--dry-run]
                             put every piece where Plasma, KWin and systemd look for it (links into this repo,
                             units, plasmashell's environment, shortcuts); safe to re-run (atom/install.py)
    rice.py doctor           is the rice whole here? the machine's capabilities and features (settings
                             `features` {name: auto|on|off}), the displays, and every installed piece
    rice.py version          Atom's version
    rice.py manager [check|doctor]
                             JSON for Atom Manager (the launcher's settings page): version, updates, the
                             machine, features, credits; check asks the repo's home first (atom/manager.py)
    rice.py update check|start|channel|rollback ...
                             the updater: releases on your channel (stable, beta, alpha), updating in the
                             background with a backup and a rollback (atom/updater.py has the whole story)
    rice.py release VERSION [--critical SUMMARY]
                             for maintainers: set the version, date the changelog, commit, tag vVERSION
                             (annotated; --critical marks it a security fix); pushing is yours
    rice.py ui show          JSON: the UI size settings and every screen's size (standard and effective)
    rice.py ui set [--auto true|false] [--size F] [--screen X --own F|--own auto]
                             the UI size: automatic (each screen's standard size x the overall size) or one
                             size everywhere; --own sets (or clears) one screen's own size; applied live
    rice.py tiling toggle|tile|float|status [--screen focused|<output>|<display id>]
                             auto-tiling per screen (Krohnkite; floating unless a screen is set to tile;
                             default screen: the focused window's)
    rice.py displays [--json|--fix|--ask]
                             the monitors: identity, size, UI size, whether they're arranged soundly (overlaps,
                             gaps); --fix applies the proposed arrangement, --ask offers it in a notification
    rice.py tv-focus [on|off|toggle|status|sync] [--tv ID|CONN|NAME] [--keep-windows] [--rgb]
                             TV focus mode: disable all non-TV displays (saving & restoring the layout and
                             windows) so the TV gets the stage (bin/tv-focus.py)
    rice.py preset save|load|delete <name>
                             presets: every screen's wallpaper (and the one that drives the
                             theme) under a short name, to switch whole looks at once
    rice.py presets          JSON list of the presets, with thumbnails (for the picker)
    rice.py theme show       JSON for the Theme page: a screen's mood, wallpaper swatches, accents
                             (auto and current) and its overrides
    rice.py theme set [--mood M|auto] [--primary HEX] [--secondary HEX] [--tertiary HEX]
                      [--intensity F]
                             hand-picked colours for a screen (--screen, default focused; or all),
                             re-themed live. They last until a new wallpaper is picked on that
                             screen, unless saved: `preset save` keeps them (a preset is a theme)
    rice.py theme reset      back to the wallpaper's own colours

    --screen all|focused|<output>   which screens get the wallpaper (default: focused,
                                    the one KWin reports as active; kglobalaccel caches
                                    a shortcut's Exec line until relogin, so this default
                                    is what plain `rice.py next` shortcuts get)

Each screen keeps its own wallpaper. The last one picked drives the global theme
(colour scheme, terminals, window borders); each bar's islands and the widgets on
it follow their own screen's wallpaper (palette-<output>.json + Colorizer over D-Bus).
The work is done by the atom package (atom/__init__.py lists its parts); what goes wrong is logged to
~/.local/state/rice/rice.log, and a re-theme that couldn't apply a step exits non-zero naming it.

Writes / applies:
    ~/.local/state/rice/palette.json            global palette (last wallpaper picked)
    ~/.local/state/rice/palette-<output>.json   per-screen palette for the widgets on that bar, with
                                                `_layout` (where the desktop clock and music card sit on that
                                                wallpaper) and `_desk` (com.viviatech.desk)
    ~/.local/share/color-schemes/Rice{A,B}.colors  KDE colour scheme (alternated so
                                                Plasma always sees a "new" scheme)
    ~/.local/share/konsole/Rice-<hash>.*        Konsole scheme + profile, hot-swapped into open sessions
    ~/.config/alacritty/plasma-rice.toml
    templates/*                                 e.g. ~/.config/starship.toml
    kwinrc [Round-Corners]                      gradient window border (primary -> tertiary), per screen
    the icon theme, the look-and-feel's splash palette, VS Code, btop, MangoHud, Zen, fastfetch,
    keyboards on Automatic (rgb.py), the login screen's stage (boot.py)
Settings: ~/.config/atom-plasma/settings.json over the repo's settings.default.json: soft_tint (how far the soft mood's surfaces lean toward
Tokyo Night's indigo), depth (extra darkness for dark surfaces), light_ui (light wallpapers turn the
desktop light: frosted Plasma Style "Rice-Light", a light KDE scheme, white-frost islands and popups;
terminals and apps keep a dark twin palette), ui {auto (default true: each screen gets the standard size
for its pixel density and viewing distance, atom/displays.py), size (the overall preference: x that with
auto, the size itself without), top (the Glimpse band next to the bar widgets), clock_pt (the bar clock's
points at size 1)}, displays {<display id>: {size}} (one screen's own size), icon_theme, desk_media (the
display id whose desktop clock carries the music card and Clawd; by default the only screen, else one beside
the main bar's), weather {"city": ...} (weather.py), terminal {font, size, opacity, padding}, wallpaper_dir,
wallhaven_* (wallhaven.py), update_check (update-check.py). Display ids: `rice.py displays`. The current-wallpaper symlink is ~/.local/state/rice/wallpaper.
"""
import json
import sys
from pathlib import Path

from atom import displays, presets, screens, theme, tiling, util, walls


def launcher_styles():
    """The launcher's styles: simplified (its Stage.qml) and every ui/styles/NAME/ holding a Stage.qml."""
    d = util.ROOT / "plasmoids/com.viviatech.launcher/contents/ui/styles"
    return ["simplified"] + sorted(x.name for x in d.iterdir() if (x / "Stage.qml").exists()) if d.is_dir() else ["simplified"]

def main(args):
    target = "focused"
    if "--screen" in args:
        i = args.index("--screen")
        if i + 1 >= len(args) or args[i + 1].startswith("--"):
            sys.exit("--screen takes all, focused or an output name")
        target = args[i + 1]
        del args[i:i + 2]
    arg = args[0] if args else "random"
    util.STATE.mkdir(parents=True, exist_ok=True)

    if arg == "thumbs":
        for w in walls.walls():
            walls.thumb(w)
    elif arg == "walls":      # the picker's list (file names, thumbnails built): one list of formats, walls.EXTS
        for w in walls.walls():
            walls.thumb(w)
            print(w.name)
    elif arg == "check":      # servicemenu.sh: can these files be wallpapers? names the ones that can't
        bad = [f"{f}: {why}" for f in args[1:] if (why := walls.unusable(Path(f).expanduser()))]
        if bad:
            sys.exit("\n".join(bad))
    elif arg == "wallpaper-dir":
        print(walls.WALLDIR)
    elif arg == "page":
        print(json.dumps(theme.page()))
    elif arg == "walls-index":       # every wallpaper's mood, hue and palette (Atom's colour wheel)
        from atom import wallindex
        print(wallindex.write())
    elif arg == "launcher-data":     # the launcher's own data: Steam's art for the games, when apps were used
        from atom import home
        print(home.write())
    elif arg in ("backdrop", "blur"):     # the launcher's and the power page's backdrop (Atom Prefs reads it live)
        valid_bd = ("solid", "satin", "aurora", "matte", "clear", "liquid", "noise", "none")
        if len(args) < 2 or args[1] not in valid_bd:
            sys.exit("rice.py backdrop " + "|".join(valid_bd))
        util.hold_lock()
        cfg = util.user_settings()
        cfg.pop("blur", None)       # (its name before 1.1)
        cfg.setdefault("backdrop", {})["style"] = args[1]
        util.save_settings(cfg)
        print(args[1])
    elif arg == "selector":         # the focus's highlight style (Rice Selector; Atom Prefs reads it live)
        from atom import selectors
        if len(args) < 2:
            now = selectors.current()
            for st in selectors.discover():
                print(("* " if st["id"] == now else "  ") + f"{st['id']:<12} {st['name']}" + ("" if st["builtin"] else "  (yours)"))
        elif not selectors.choose(args[1]):
            sys.exit("rice.py selector " + "|".join(st["id"] for st in selectors.discover()))
        else:
            print(args[1])
    elif arg == "top":              # the top bar's own size (palettes' _topScale: Glimpse reads them live)
        if len(args) < 3 or args[1] != "size":
            sys.exit("rice.py top size F   (1 = the standard size on every screen)")
        try:
            v = round(max(screens.TOP_RANGE[0], min(screens.TOP_RANGE[1], float(args[2]))), 2)
        except ValueError:
            sys.exit("the size is a number (1 = the standard size)")
        util.hold_lock()
        cfg = util.user_settings()
        (cfg.get("ui") or {}).pop("top", None)      # (the old ratio to the taskbar's size: replaced)
        cfg.setdefault("top", {})["size"] = v
        util.save_settings(cfg)
        screens.retop()
        print(v)
    elif arg == "bar":              # the bar's islands: their glass (Panel Colorizer looks, every bar)
        from atom import panel
        if len(args) < 3 or args[1] != "style" or args[2] not in panel.BAR_STYLES:
            sys.exit("rice.py bar style " + "|".join(panel.BAR_STYLES))
        util.hold_lock()
        cfg = util.user_settings()
        cfg.setdefault("bar", {})["style"] = args[2]
        util.save_settings(cfg)
        screens.restyle_bars()
        print(args[2])
    elif arg == "launcher" and len(args) >= 2 and args[1] == "style":   # which launcher opens (read live, at the next opening)
        styles = launcher_styles()
        if len(args) < 3 or args[2] not in styles:
            sys.exit("rice.py launcher style " + "|".join(styles))
        util.hold_lock()
        cfg = util.user_settings()
        cfg.setdefault("launcher", {})["style"] = args[2]
        util.save_settings(cfg)
        print(args[2])
    elif arg == "launcher":         # the launcher's own size (Atom Home reads settings.json live)
        if len(args) < 3 or args[1] != "size":
            sys.exit("rice.py launcher size F   (1 = the standard size on every screen)\n"
                     "rice.py launcher style " + "|".join(launcher_styles()))
        try:
            v = round(max(0.6, min(2.0, float(args[2]))), 2)
        except ValueError:
            sys.exit("the size is a number (1 = the standard size)")
        util.hold_lock()
        cfg = util.user_settings()
        cfg.setdefault("launcher", {})["size"] = v
        util.save_settings(cfg)
        print(v)
    elif arg == "displays":
        ds, cfg = displays.probe(), util.settings()
        if "--json" in args:
            print(json.dumps(displays.summary(ds, cfg)))
        elif "--fix" in args:
            fix = displays.proposal(ds)
            if fix and not displays.apply_fix(fix):
                sys.exit("kscreen-doctor didn't take: " + fix)
            print(fix or "nothing to fix")
        elif "--ask" in args:
            if displays.ask(ds):
                theme.screens_changed()
        else:
            print(displays.report(ds, cfg))
    elif arg == "tv-focus":
        import subprocess
        r = subprocess.run([sys.executable, str(util.ROOT / "bin/tv-focus.py"), *args[1:]])
        sys.exit(r.returncode)
    elif arg == "install":
        from atom import install
        print(install.install(dry="--dry-run" in args))
    elif arg == "doctor":
        from atom import doctor
        text, bad = doctor.report()
        print(text)
        sys.exit(1 if bad else 0)
    elif arg == "ui":
        sub = args[1] if len(args) > 1 else "show"
        if sub == "show":
            print(json.dumps(theme.ui_info()))
        elif sub == "set":
            theme.ui_set(args, None if target == "focused" and "--own" not in args else target)
        else:
            sys.exit("rice.py ui show|set ...")
    elif arg == "tiling":
        sub = args[1] if len(args) > 1 else "status"
        if sub == "status":
            print(json.dumps(tiling.state()))
        elif sub in ("toggle", "tile", "float"):
            print(tiling.set_mode(target, sub))
        else:
            sys.exit("rice.py tiling toggle|tile|float|status [--screen X]")
    elif arg == "screens":
        print(json.dumps(theme.screens_info()))
    elif arg == "presets":
        print(json.dumps(theme.presets_info()))
    elif arg == "screens-changed":     # plugged in or out: palettes, bars and borders follow (com.viviatech.desk asks)
        theme.screens_changed()
    elif arg == "setup":
        theme.setup()
    elif arg == "theme":
        theme.theme_command(args[1] if len(args) > 1 else "show", target, args)
    elif arg == "preset":
        sub, name = (args[1:3] + ["", ""])[:2]
        if sub not in ("save", "load", "delete"):
            sys.exit("rice.py preset save|load|delete <name>")
        util.hold_lock()
        if sub == "save":
            presets.preset_save(name, screens.screens())
        elif sub == "delete":
            presets.preset_delete(name)
        else:
            theme.pick("", target, preset=name)
    elif arg == "manager":
        from atom import manager
        manager.main(args[1:])
    elif arg == "modules":
        from atom import modules
        modules.main(args[1:])
    elif arg == "update":
        from atom import updater
        updater.main(args[1:])
    elif arg == "release":
        from atom import release
        release.main(args[1:])
    elif arg in ("version", "--version"):
        import atom
        print(f"Atom Desktop {atom.__version__}")
    elif arg.startswith("-"):
        sys.exit(__doc__)
    else:       # next | prev | random | restore | an image
        theme.pick(arg, target)


if __name__ == "__main__":
    main(sys.argv[1:])
