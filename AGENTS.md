# Atom Desktop — Agent Guide

> Read this before making architectural or code changes. For full internals see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); for build/test workflow see [CONTRIBUTING.md](CONTRIBUTING.md).

## 1. What This Project Is

**Atom Desktop** (Atom for short) by [ViVia Technologies](https://viviatechnologies.com/atom/) ([`ViviaTech/atom-desktop`](https://github.com/ViviaTech/atom-desktop) / `~/.config/plasma-rice`) is **a desktop shell built on KDE Plasma**. It started as a KDE Plasma 6 rice called Atom Plasma; the internal names from that time stay for compatibility (see Naming).

- **Not a rice / dotfile pack:** Atom replaces nearly every user-facing Plasma surface (bar/islands, morphing sheets, launcher, finder/KRunner, window switcher, tray, notifications, control center, calendar, clipboard, power/splash/logout, and System Settings) with first-party QML, Python, C++20, C, and GLSL components, plus its own release/channel/rollback updater.
- **Not a fork of KDE or KWin:** **Atom is a non-invasive layer on top of KWin (Wayland) and KDE Frameworks 6.** KWin, Qt 6, KF6 (Kirigami, KCMUtils, KIO, TaskManager, Runner, Solid, PowerDevil, NetworkManager/BlueZ/KScreen backends) are the stable chassis; Atom owns the desktop UX, adaptive theming engine, settings host, and module ecosystem.
- **Not a desktop environment, distro or fork (yet):** KWin, the session and login manager, KDE Frameworks, the KDE apps and plasmashell (which hosts Atom's bar widgets) are KDE's. Describe Atom as "a desktop shell built on KDE Plasma".
- **Naming:** user-facing text says "Atom Desktop", or "Atom" where that's clear; never "Atom Plasma" (it puts KDE's product name in ours and reads like an official KDE edition) or "rice". Internal ids stay as they are, because installs and the updater depend on them: `~/.config/plasma-rice`, `rice.py` (the `atom` command is the public face), `~/.config/atom-plasma/`, `~/.local/state/rice/`, `atom-plasma-*` units, `qml/Rice`, `com.viviatech.rice`, `X-AtomPlasma` markers, and the root-installed boot/login files (renaming those would force a sudo reinstall).
- **Hard platform rule:** Build exclusively on public, stable APIs (Qt 6, KF6, KWin scripts/effects, Wayland protocols, config files). Never patch Plasma applications or import their private QML. Discover KDE parts at runtime via metadata rather than hardcoding lists that a Plasma release can rename.

---

## 2. Three-Tier Architecture (Target Model)

All new work and upcoming refactors organize the repository into three clear tiers:

### Tier 1 — Atom Core (Always-On Shell & Platform)
The irreducible shell layer shared by every Atom install:
- **Design System (`qml/Rice/`):** Design tokens (`atom/tokens.py` → generated `Tokens.qml`), per-screen `RicePalette`, shared controls, motion/colour helpers (`Motion.js`, `Color.js`), and generic runtime utilities (`WatchedJson`, `PortalHost`, `RiceShell`, `BarFit`), and `Selector`, the one focus highlight every keyboard/pad-walked page uses (never a page's own sliding ring; how it moves is a swappable style: `qml/Rice/selectors/README.md`). *Must remain free of module-specific widgets or business logic.*
- **Desktop Shell (`qml/Atom/`, `pkg/atom-native/`, core `plasmoids/`, `kwin/`, `lnf/`):** `Atom.Shell` switchboard, `Atom.Native` C++ plugin (`BlurBehind`, `InputMask`, `Bus`, `FileWatch`, `Tray`, `KRunner`, `WindowRest`), morphing `SheetWindow` + optical GLSL shaders (`LiquidBar`, `Backdrop`, `Glass`), Launcher (`com.viviatech.launcher`, styles, `ThemeStudio`, `Atom Manager`), Finder (`org.kde.krunner`), Glimpse top-edge switcher, Status/Control Center/Tray/Notifications/Toasts/Calendar/Clipboard, Power overlay, Desk clock/weather/media, Splash/Logout.
- **Adaptive Theme Engine & Display Reconciler (`atom/`, `bin/displayd.py`):** Wallpaper-driven OKLab palette v2, per-screen palettes, cross-app/terminal/editor theming, EDID monitor identity & arrangement check/fix, CSS-reference-pixel UI sizing, saved presets.
- **System Settings Host (`pkg/atom-settings/`, `qml/AtomSettings/`):** Standalone C++20/Qt6/KF6 app hosting KDE QML KCMs via `KQuickConfigModuleLoader`, runtime discovery, Atom glass skin (`UrlInterceptor` + Union CSS + per-process color scheme), explicit Apply flow, custom `DisplayPage`, and Atom pages.
- **Lifecycle & Module Runtime (`atom/modules.py`, `atom/updater.py`, `atom/doctor.py`, `atom/install.py`, `atom/migrate.py`):** Release channels, backup/rollback updater, diagnostics, migrations, and the unified module host/contract.

### Tier 2 — Native Modules (`tier: "native"`)
First-party **core desktop capabilities** that belong to Atom Desktop's identity, ship in-tree, and auto-enable when the machine has the required hardware or dependency. Because they are native capabilities, **their implementation may remain woven into the core repo layout** (`atom/`, `bin/`, `qml/Atom/`, `qml/AtomSettings/`, `pkg/`, `plasmoids/`, `systemd/`), while registering through the unified module registry (`tier: "native"`, `auto | on | off`, capability probes, units, and settings):
- **`gamekeeper`** (Game Keeper; was `gamepad`, still read from settings) — the games package: couch/TV controller desktop navigation (`bin/pad.py`, `atom-plasma-pad.service`), Wayland input method (`pkg/atom-pad-im`), on-screen keyboard (`Keyboard.qml`), `Atom.Native` Gamepad integration; Steam game tuning (`atom/gamekeeper/`, `bin/gamekeeper` for Steam launch options, `atom-plasma-gamekeeper.timer` + `-steam.path`: Proton builds, shader caches, per-game profiles, session logs); its Settings page (Settings › Atom › Game Keeper). Each unit needs its own capability (`unit_needs`: the controller `uinput`, the tuning `steam`). Defaults suit anyone; what is specific to a setup (DW-Proton updates, the NVIDIA cache environment) is opt-in, and launch options change only for games handed over (`gamekeeper adopt`). The tuning imports nothing from the rest of Atom: a game launch must never depend on it.
- **`tv_focus`** (`tv-focus`) — Single-TV display switch with EDID layout + window snapshot/restore (`bin/tv-focus.py`, `atom/js/tv-focus-*.js`, `displayd` disconnect recovery).
- **`tiling`** — Per-screen auto-tiling via Krohnkite (`atom/tiling.py`, `bin/tiling.sh`, `com.viviatech.tiling`, `Meta+Alt+T`).
- **`islands`** — Glass island bar layout via Panel Colorizer (`atom/panel.py`).
- **`battery_saver`** — Laptop battery refresh-rate saver (`bin/battery-saver.py`, UPower sync; never touches Wi-Fi/BT radios).
- **`keyboard_lights`** — Keyboard RGB synced to screen accents (`bin/rgb.py`, `asusd` / Razer hidraw, DPMS sleep watch).
- **`boot_theme` / `login_theme`** — Bootloader, splash, and login screen theming (`atom/boot.py`, `bin/boot.py`, Limine, Plymouth, Plasma Login Manager).
- **`room`** — Generic Smart Room / Lighting **connector & UI shell** (`qml/Atom/RoomLight.qml`, `qml/Atom/panels/Room.qml`, Control Center room row). **Hard driver rule:** Atom ships ONLY the generic Room connector protocol/UI and stays hidden when no driver answers; **individual lamp/light hardware drivers are optional user-local plugins/services and MUST NEVER be shipped or pushed to this repository.**

### Tier 3 — Optional / Extension Modules (`tier: "optional"` + User Drop-Ins)
Personal, AI, voice, or distro-specific integrations outside the core desktop shell identity. **Unlike Native Modules, Optional Modules MUST NOT be woven into Core.** Built-in optional modules live self-contained under `modules/<id>/`; user drop-ins live in `~/.config/atom-plasma/modules/<id>/` (see [modules/README.md](modules/README.md)):
- **`claude`** — Claude Code hooks, Clawd mascot (bar/roof/desk/popup), usage rings (`modules/claude/`).
- **`gemini`** — Gemini / Antigravity / T3 Code usage meter and gravity waves (`modules/gemini/`).
- **`voice`** — Local-speech + LLM desktop voice assistant (`modules/voice/`).
- **`update_check`** — Arch/CachyOS + CVE update advisor (`modules/update-check/`; *currently in `bin/update-check.py` + `caps.py`, scheduled for extraction*).
- **Third-party drop-ins & user room drivers** — User-installed modules (ChatGPT, Grok, Codex, etc.) and local Room lighting drivers outside the repo.

**Hard boundary:** Atom Core MUST NEVER hardcode, import, or branch on optional module IDs, and MUST NEVER ship personal lamp/light hardware drivers. Optional modules integrate strictly through the module contract (`module.json` manifest, `Atom.Prefs`, `Bus`, `PortalHost`, dynamic bar slots / panels / control-center extension points, `systemd`, and `setup` scripts).

---

## 3. Going-Forward Rules (Active Immediately)

Until the refactoring below is complete, parts of the codebase still reflect the legacy layout (`caps.py` vs `modules.py`, `Room` inside `qml/Atom/`, `Clawd`/`Gemini` inside `qml/Rice/`, hardcoded IDs in `atom/modules.py` and `atom/panel.py`). Follow these rules on **every** change starting now:

1. **Stop deepening Core ↔ Module coupling.**
   - Do **not** add new optional-module QML to `qml/Rice/` or `qml/Atom/`.
   - Do **not** add new optional-module Python to `atom/`.
   - Do **not** add new `if mod["id"] == ...` branches in `atom/modules.py`, `atom/panel.py`, or `qml/Atom/Shell.qml`.
2. **Design new capabilities against the module contract.**
   - New native desktop features (like `tv-focus` or future hardware/workflow modules) should expose a clean capability check, toggleable `auto | on | off` state, units/hooks, and declarative config rather than scattering one-off checks across Core.
3. **Keep `qml/Rice/` purely design-system & generic primitives.**
   - Tokens live in `atom/tokens.py` (which generates `qml/Rice/Tokens.qml` on every `rice.py` run — never edit `Tokens.qml` by hand).
4. **Preserve backwards compatibility during refactors.**
   - Existing user settings (`~/.config/atom-plasma/settings.json`), state (`~/.local/state/rice/`), caches (`~/.cache/rice/`), and CLI entrypoints (`rice.py`) must remain compatible or migrate cleanly through `atom/migrate.py`.
5. **Preserve product invariants.**
   - **Controller-first UX:** Every shell surface, launcher page, and settings page stays navigable by D-pad/gamepad with visible focus and input-mode hints.
   - **Calm, uniform visual language:** Modern minimal sci-fi, wallpaper-driven palette roles (no hardcoded accent colours), critically damped springs, no ruled-line clutter.
   - **Connectivity safety:** Battery/power features must never enable Wi-Fi power save, PCIe ASPM/runtime PM on network cards, or rfkill/BT tricks.

---

## 4. Planned Refactoring Roadmap

Execute incrementally, one tested phase/PR at a time:

1. **Phase 1 — Unified Tiered Module Contract:**
   - Unify `atom/caps.py` (`FEATURES`) and `atom/modules.py` into a single tiered module registry (`tier`: `native` | `optional` | `user`) supporting `auto | on | off`, capability probes, declarative config schemas, `systemd` units, `setup`/`doctor` hooks, and UI extension points (bar slots, sheet portals/panels, control-center cards, settings pages).
   - Remove hardcoded `claude` / `gemini` branches from `atom/modules.py` (`_sync_hooks`), `atom/panel.py` (`TEMPLATE`), `atom/install.py`, `atom/doctor.py`, and `qml/Atom/Shell.qml` (`panels` map).
2. **Phase 2 — Extract Optional Modules Out of Core:**
   - Move `qml/Rice/{Clawd*,Claude*,Gemini*}`, `atom/{claude,gemini}.py`, `plasmoids/com.viviatech.{claudeusage,geminiusage}`, and their `bin/`/`systemd/` files into `modules/claude/` and `modules/gemini/` (each self-contained).
   - Extract `bin/update-check.py` + timers into `modules/update-check/`, publishing structured state/events rather than coupling directly to Clawd.
3. **Phase 3 — Native Room Connector & Native Module Polish:**
   - Refactor native `room` (`qml/Atom/RoomLight.qml`, `qml/Atom/panels/Room.qml`, Control Center room section) into a clean, device-agnostic **connector** that talks to user-provided local lighting drivers (shipping zero hardware-specific lamp/strip/screen drivers in the repo).
   - Keep `gamekeeper`, `tv_focus`, `tiling`, `islands`, `battery_saver`, `keyboard_lights`, `boot_theme`, `login_theme`, and `room` woven cleanly in Core while uniformly registered as `tier: "native"` modules.
4. **Phase 4 — Settings & UI Consolidation:**
   - Unify `AtomSettings` (`AtomFeaturesPage`, `AtomPadPage`, `AtomBatteryPage`) and `ThemeStudio` (`Misc Modules`) around the tiered model: Native Modules and their configuration live cleanly in `AtomSettings`; Optional/Drop-in Modules share one consistent management UX.
5. **Phase 5 — Identity, CLI & Host Polish:**
   - Update public documentation (`README.md`, `docs/ARCHITECTURE.md`, `modules/README.md`) to reflect the identity: Atom Desktop, a desktop shell built on KDE Plasma (done 2026-12-07).
   - Introduce a canonical `atom` CLI entrypoint (keeping `rice.py` as a backwards-compatible shim) and plan any config/state path cleanup via `atom/migrate.py`.
   - Evaluate whether `plasmashell` + Panel Colorizer remains the best bar host long-term or should become an adapter/be replaced by a direct layer-shell bar.

---

## 5. Engineering & Verification Quick Reference

- **Never poll when you can watch:** Use `WatchedJson` (`Atom.Native` `FileWatch`), D-Bus, or KWin signals; hidden bars (`Shell.barShown(screen) === false`) must do no work; no looping animations in panel widgets.
- **A window is not free:** each shell window is a render thread (~13 MB of RAM) plus its buffers. Map it only where it can be used (`Shell.near(screen)`, or only while it has something to show) and release it while hidden (`WindowRest`). Process-wide memory settings for plasmashell live in `pkg/atom-native/src/lean.cpp`; apps started from the shell inherit its environment, so anything passed in that way is removed there once read. Measure with `tools/memory.py` (PSS + swap, never VmRSS).
- **No process per read:** Read local files via `XMLHttpRequest`; invoke commands via `RiceShell` only for actions.
- **QML conventions:** Declare inputs as `required property`; qualify identifiers (`root.x`, `stage.pal`) in all new code; never bind to `Bus.state` (listen to `Bus.message` instead); use `Tokens.ms(...)` and `RicePalette` rather than hardcoded values.
- **Python conventions:** Use `util.run([...])` (no `shell=True`), atomic writes via `util.write_if_changed` / `util.save_json`, and `util.log` / `util.warn`.
- **Native builds:**
  - `pkg/atom-native/build.sh` (`Atom.Native` QML C++ plugin)
  - `pkg/atom-settings/build.sh` (`atom-settings` standalone C++20/Qt6/KF6 app)
  - `pkg/atom-pad-im/build.sh` (or `rice.py install`, which rebuilds when newer)
- **Tests (run before committing):**
  - Full Python + golden + QML lint + offscreen suite: `python3 -m unittest discover -s tests`
  - QML lint only (uses Qt 6 `/usr/lib/qt6/bin/qmllint`): `python3 -m unittest tests/test_qmllint.py`
  - Nested KWin + plasmashell shell tests (always test UI changes nested before live): `tools/nested/test-*.sh`
  - Atom Settings 57-KCM conformance test: `tools/nested/test-settings-conformance.sh`
  - System health check: `./rice.py doctor`
