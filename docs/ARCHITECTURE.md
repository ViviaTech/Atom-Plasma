# How Atom Desktop Is Built

Built by [ViVia Technologies](https://viviatechnologies.com/atom/) ([GitHub](https://github.com/ViviaTech/atom-desktop)).

**Atom Desktop** is **a desktop shell built on KDE Plasma**. Rather than forking KDE or patching Plasma applications, Atom layers first-party QML, Python, C++20, C, and GLSL surfaces strictly over public, stable APIs (KWin on Wayland, Qt 6, KDE Frameworks 6, Wayland protocols, D-Bus, and standard config files).

It splits cleanly into three halves that communicate through watched JSON state, D-Bus, and CLI commands:

- **The theme & platform engine** (`atom/`, Python): analyses wallpapers in OKLab, reconciles EDID display topologies, generates design tokens & Plasma/Union styles, manages tiered modules, and handles channel updates & rollbacks.
- **The desktop shell** (`qml/Rice/`, `qml/Atom/`, `plasmoids/`, `pkg/atom-native/`, `kwin/`): renders the islands bar, morphing sheets & optical GPU glass shaders, launchers, finder, tray, notifications, Control Center, desk layer, and controller OSK — reacting live via inotify (`WatchedJson`).
- **Atom Settings** (`pkg/atom-settings/`, `qml/AtomSettings/`): standalone C++20/Qt6/KF6 System Settings host that discovers KDE QML KCMs at runtime via `KQuickConfigModuleLoader`, skins them with `UrlInterceptor` + generated Union CSS, and hosts Atom's own native module & Display pages.

---

## Three-Tier Architecture

1. **Tier 1 — Atom Core (Always-On Shell & Platform):**
   Pure design system (`qml/Rice/`), desktop shell (`qml/Atom/`, `pkg/atom-native/`, core `plasmoids/`, `kwin/`, `lnf/`), adaptive theme & EDID reconciler (`atom/`, `bin/displayd.py`), System Settings host (`pkg/atom-settings/`, `qml/AtomSettings/`), and lifecycle/updater runtime (`atom/modules.py`, `atom/updater.py`, `atom/install.py`, `atom/doctor.py`).
2. **Tier 2 — Native Modules (`tier: "native"`):**
   First-party core desktop capabilities woven cleanly into Core and registered uniformly in `atom/modules.py` (`auto | on | off`, capability probes, systemd units, Atom Settings integration): `tiling`, `islands`, `keyboard_lights`, `battery_saver`, `boot_theme`, `login_theme`, `gamepad`, `tv_focus`, and the device-agnostic `room` lighting connector (user-local drivers in `~/.config/atom-plasma/room.json`; zero hardware drivers in-repo).
3. **Tier 3 — Optional & User Drop-In Modules (`tier: "optional"` / `"user"`):**
   Self-contained integrations under `modules/<id>/` (`claude`, `gemini`, `voice`, `update-check`) and `~/.config/atom-plasma/modules/<id>/`. Each owns its own `module.json`, `setup.py`, and optional `plasmoid/`, `qml/<Uri>/`, `bin/`, and `systemd/`. Core never hardcodes, imports, or branches on optional module IDs (enforced by unit tests in `tests/test_modules.py`).

---

## Repository Layout

| Path | What it is |
| --- | --- |
| `bin/atom`, `rice.py` | Canonical `atom` CLI entrypoint (linked to `~/.local/bin/atom`) and backwards-compatible `rice.py` implementation. |
| `atom/` | Python engine: tiered module registry (`modules.py`), capability probes (`caps.py`), OKLab palettes & tokens (`palette.py`, `theme.py`, `tokens.py`), EDID displays & reconciler (`displays.py`, `screens.py`, `reconcile.py`), bar islands (`panel.py`), Union settings skin (`settings_skin.py`), updater/install/doctor/migrate, KWin scripting (`kwin.py`, `kwinscript.py`, `js/`). |
| `modules/` | Built-in Optional Modules (`claude/`, `gemini/`, `voice/`, `update-check/`), each self-contained with its own `module.json`, `setup.py`, and optional `plasmoid/`, `qml/`, `bin/`, `systemd/`. See [modules/README.md](../modules/README.md). |
| `qml/Rice/` | Pure Design System & generic runtime primitives (`import Rice`): generated `Tokens`, per-screen `RicePalette`, `WatchedJson`, `PortalHost`, `RiceShell`, `BarFit`, `PopupIn`, `PopupHeader`, `Selector` (the focus highlight; its styles in `qml/Rice/selectors/`, user styles in `~/.config/atom-plasma/selectors/`), and JS helpers (`C`, `M`, `Session`, `WatchSupport`). Contains zero module-specific widgets. |
| `qml/Atom/` | Desktop Shell (`import Atom`): `Shell` switchboard (dynamic panel/portal registry), `Windows`, `Notify`, `Prefs`, `RoomLight` generic connector, `SheetWindow` + optical GLSL shaders (`Backdrop`, `LiquidBar`, `Glass`), panels (`qml/Atom/panels/`), `Power`, `Toasts`, `Pad` + `Keyboard`. |
| `qml/AtomSettings/` | Standalone Atom Settings UI, custom `DisplayPage`, native module pages (`AtomFeaturesPage`, `AtomBatteryPage`, `AtomPadPage`), and Union/Kirigami skin overrides. |
| `pkg/` | Native builds: `atom-native` (`Atom.Native` QML C++ plugin: `BlurBehind`, `InputMask`, `Bus`, `FileWatch`, `Tray`, `KRunner`, `Gamepad`, `WindowRest`), `atom-settings` (C++20/Qt6/KF6 settings host), `atom-pad-im` (Wayland text input method), plus optional PKGBUILDs. |
| `plasmoids/` | Core Plasma 6 bar & desk widgets (`com.viviatech.{launcher,glimpse,desk,clock,status,sysstats,session,tiling,shell}`). |
| `kwin/` | `rice_islands` KWin script (tracks pointer/fullscreen to show islands on one screen at a time) plus `rice_window` and `rice_popups` motion effects. |
| `lnf/` | Look-and-feel package (`com.viviatech.rice`): splash and logout screens. |
| `plasma-style/`, `templates/` | Plasma Style SVG/color generator and app/terminal/editor templates. |
| `systemd/` | Core & native module user units (`atom-plasma-displayd`, `atom-plasma-updater`, `atom-plasma-rgb*`, `atom-plasma-pad`). |
| `bin/` | Core helper commands run by units, widgets, and shortcuts (`atom`, `displayd.py`, `rgb.py`, `pad.py`, `gamekeeper`, `tv-focus.py`, `weather.py`, `agenda.py`, `wallhaven.py`, `battery-saver.py`, `systemsettings`). |
| `tests/` | `python3 -m unittest discover -s tests`: engine golden tests, 20+ display topologies, module boundary guards, shader & offscreen QML suites, and Qt 6 `qmllint` over Core + `modules/`. |
| `tools/` | Isolated nested KWin + plasmashell test harness (`tools/nested/`), uinput test pointer, and screenshot sheets. |

---

## How a Change of Wallpaper Reaches the Screen

1. `atom next` (or the Theme page) picks an image. `atom/theme.py` analyses it in OKLab, builds a palette, and applies it across the KDE colour scheme, Plasma Style, Atom Settings Union CSS, terminals, VS Code, Zen, and keyboard RGB. Each screen gets its own `~/.local/state/rice/palette-<connector>.json` (plus `_desk.overlays` populated dynamically from enabled modules).
2. Every widget owns a `RicePalette { output: Screen.name }`. Its `WatchedJson` receives the inotify event through `Atom.Native`'s shared `FileWatch`, reads the file via `XMLHttpRequest` (zero subprocesses), and updates every colour binding instantaneously.

User settings live in `~/.config/atom-plasma/settings.json` over `settings.default.json`. `Atom.Prefs` watches that file live across every widget (`Prefs.moduleEnabled`, `Prefs.moduleMode`, `Prefs.moduleOpt`, `backdropStyle`, `barStyle`, `launcherStyle`, `launcherSize`).

---

## Inside `plasmashell`

- **One switchboard (`Atom.Shell`).** Holds which panel is open (`kind`), on which screen, and the island rectangle it grew from. Bar widgets call `Shell.toggle(...)`; each screen's `SheetWindow` renders the active panel or registered `PortalHost` popup.
- **One set of islands.** Every screen has a bar, while KWin's `rice_islands` script shows islands on one screen at a time and broadcasts `{screen, covered, pointer}` over D-Bus (`org.viviatech.Atom`, `/Atom`, `Post`). Widgets on hidden bars (`Shell.barShown(screen) === false`) stop their timers and file reads.
- **Desk overlays (`com.viviatech.desk`).** `ClockWindow.qml` exposes a generic `setNotice(id, ...)` / `clearNotice(id)` API and loads enabled modules declaring `ui.desk_clock_qml` dynamically via `Loader`, keeping the Core desk plasmoid decoupled from optional modules.
- **The launcher (`com.viviatech.launcher`).** Supports pluggable styles (`ui/styles/<name>/Stage.qml`, including `atom` and `simplified`) sharing `HomeModel`, `ThemeModel`, `ThemeStudio` (Wallpapers, Colours, Saved looks, Launcher, Desktop, Lighting, Misc Modules), and `Atom Manager`.

---

## Bar Host Architecture Evaluation (`plasmashell` + Panel Colorizer vs. Direct Layer-Shell Bar)

Currently, Atom hosts its bar inside `plasmashell` using Plasma panel containments + **Panel Colorizer** (`luisbocanegra.panel.colorizer`) for per-island geometry, docked/free preset switching, and KWin panel strut management, while Atom owns all widgets, popups (`SheetWindow`), GPU shaders (`LiquidBar`), tray (`Atom.Native Tray`), notifications, and launcher.

### Trade-offs
- **Strengths of `plasmashell` + Panel Colorizer (current adapter):**
  - Free integration with Plasma's multi-monitor containment lifecycle, desktop wallpaper engine (`org.kde.image`), `kglobalaccel` applet shortcuts, and Panel Colorizer's maximized-window dodge/docking state machine.
  - Zero extra resident compositor-client process alongside `plasmashell` (widgets share one Qt Quick engine, one `Atom.Shell` singleton, one `FileWatch`, and one `WindowRest` pool).
  - Third-party Plasma applets remain drop-in compatible if a user ever adds one.
- **Pain points of `plasmashell` + Panel Colorizer:**
  - External dependency on a third-party plasmoid (`luisbocanegra.panel.colorizer`) whose preset JSON schema and D-Bus object paths (`*.c<panel>.w<widget>`) are an external contract Atom has to reconcile (`atom/panel.py`).
  - Fighting `plasmashell` panel containment quirks: fractional-pixel hairline gaps, Plasma's implicit `fullRepresentation` activation bounce, KWin panel-strut vs. hidden-bar opacity workarounds, and Panel Colorizer D-Bus preset switching latency (~150–260 ms).
  - Requires `plasma-org.kde.plasma.desktop-appletsrc` scripting/rebuilds whenever bar widget ordering changes (`panel/build.py`).

### Architectural Verdict & Incremental Path
- **Keep `plasmashell` + Panel Colorizer as the default host today**, because the desk wallpaper layer, `Atom.Shell` in-process sharing, and multi-monitor containment stability are already battle-tested across 20+ monitor topologies and nested KWin suites.
- **Treat Panel Colorizer strictly as an adapter behind `atom/panel.py`:** keep island layout logic, dynamic `bar_slot` ordering, and docked/free state inside `atom/panel.py` and `kwin/rice_islands` rather than leaking Colorizer internals into widgets.
- **Long-term evolution:** Because Atom already owns `Atom.Native` (`LayerShellQt` surfaces via `SheetWindow`, `Tray`, `Bus`, `BlurBehind`, `InputMask`, `KRunner`) and `qml/Atom/LiquidBar.qml`, transitioning to a dedicated **first-party Wayland layer-shell bar** (`atom-bar` or an embedded `LayerShellQt` surface inside a slim Qt6 shell host) is completely feasible once desired: it would eliminate the Panel Colorizer dependency, give pixel-exact 120/144 Hz docked↔island spring morphing directly in QML/GLSL, and make dynamic `bar_slot` module hot-plugging instantaneous without `appletsrc` edits. Do not rush that migration until the modular platform and `atom-settings` stabilize first.

---

## Rules the Code Follows

- **Nothing polls when it can watch.** Files use `WatchedJson` (backed by `Atom.Native`'s single-inotify `FileWatch`), D-Bus and KWin push state changes, and timers run only while visible.
- **No process per read.** Local files are read with `XMLHttpRequest` (`QML_XHR_ALLOW_FILE_READ=1`); `RiceShell` runs commands only for user actions.
- **Hidden things rest.** Bars whose islands are elsewhere do zero work; full-screen surfaces release GPU resources via `WindowRest` when hidden or under fullscreen apps.
- **Writes are atomic.** The Python engine writes via `util.write_if_changed` / `util.save_json` (temp file + rename) and holds `util.hold_lock()` around read-modify-write settings updates.
- **Never bind to `Bus.state`.** Listen to `Bus.message` and cache locally.
- **Zero Core ↔ Optional coupling.** Optional modules live strictly under `modules/<id>/`; hardware-specific Room light drivers stay outside the repository in user-local services configured via `~/.config/atom-plasma/room.json`.
- **Components declare inputs as `required property`** (except dynamically `Loader.source`-instantiated overlays) and pass `python3 -m unittest tests/test_qmllint.py` cleanly.
