# Atom Desktop

**A desktop shell built on KDE Plasma**, by [ViVia Technologies](https://viviatechnologies.com/atom/) ([GitHub](https://github.com/ViviaTech/atom-desktop)).

Atom replaces everything you touch on a KDE Plasma desktop, from the bar and launcher to notifications and System Settings, and themes all of it from each screen's wallpaper. KWin and KDE Frameworks stay underneath, untouched: Atom is a layer on their public APIs, never a fork or a patch. Its surfaces (bar islands, morphing sheets, launcher, finder, window switcher, tray, notifications, Control Center, calendar, clipboard, power, splash and logout, and System Settings) are first-party QML, Python, C++20, C and GLSL, driven by a per-screen adaptive wallpaper engine. It's built to hold up on whatever is plugged in: one laptop panel, seven monitors, a portrait 4K next to an 8K and an 800×800 panel.

## Showcase

![Desktop with Liquid Glass islands, desk clock, Clawd, and Gemini](docs/showcase/desktop.jpg)

| Atom's Launcher · Liquid glass | Morphing Control Center · Satin islands |
| :---: | :---: |
| ![Atom Launcher](docs/showcase/launcher.jpg) | ![Control Center Sheet](docs/showcase/control-center.jpg) |

| Morphing Calendar · Liquid glass | Theme Page — 7 Backdrop Materials · Sanded glass |
| :---: | :---: |
| ![Morphing Liquid Glass Calendar](docs/showcase/popup.jpg) | ![Theme Page Launcher Backdrops](docs/showcase/theme-launcher.jpg) |

| Theme Page — Island Styles | Theme Page — Misc Modules · Aurora backdrop |
| :---: | :---: |
| ![Theme Page Desktop Islands](docs/showcase/theme-desktop.jpg) | ![Theme Page Misc Modules](docs/showcase/theme-modules.jpg) |

---

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/ViviaTech/atom-desktop/main/install.sh | sh
```

It checks the system first (KDE Plasma on Wayland, a Plasma version this release supports), installs what's missing (one password prompt; AUR packages build in a terminal you can watch; on non-Arch distros it lists them for you), takes the newest release on your channel and puts every piece in place. Then log out and back in, run `~/.config/plasma-rice/rice.py setup` once and `rice.py random` for a first wallpaper. `ATOM_CHANNEL=beta` (or `alpha`) before `sh` starts you on newer builds.

**Updates** come through Atom Manager (the gear at the launcher's bottom right). Releases are stable (`1.2.0`, fixes `1.2.1`), beta (`1.3.0-beta.1`) or alpha (`1.3.0-alpha.4`); a channel takes its own and every steadier one. An update keeps your build as a backup branch, installs what the new version needs, rebuilds what's compiled, restarts the shell, and goes back by itself if the desktop doesn't come back. A build with changes of your own asks first. A clone on any branch but `atom-release` is a developer copy: the updater reports releases but never touches it (`rice.py update` has the commands).

By hand (developers): clone anywhere, then `./rice.py install --dry-run`, `./rice.py install`, relog, `./rice.py setup`, `./rice.py random`, `./rice.py doctor`. `install` is safe to re-run and never overwrites files it didn't create; anything needing root is printed for you to run.

**Needs:** Plasma 6.8 on Wayland, Python 3 with Pillow, numpy, dbus-python and PyGObject, plus ImageMagick and Panel Colorizer; to build the shell's native module, CMake, Ninja, a C++20 compiler, `qt6-declarative` and `libdbusmenu-lxqt`. Optional: Darkly, Klassy, KWin better-blur-dx, Krohnkite (tiling), Claude Code and `jq` (Clawd & Claude usage module), Gemini CLI / T3 Code (Gemini usage & gravity waves module), `python-icalendar` and `python-recurring-ical-events` (Google Calendar), Limine and Plymouth (boot theming), Plasma Login Manager (login screen). *(Pre-compiled `.qsb` GPU shaders ship in the repo; `qt6-shadertools` is only needed if editing `.frag` sources.)*

---

## Surfaces & Materials

Both the **Launcher & Power Page backdrop** (`Theme → Launcher → Backdrop`) and the **Taskbar Islands & Morphing Popup Sheets** (`Theme → Desktop → Island style`) share the same 7 curated materials so you can mix and match freely:

| Material | Key | Description |
| :--- | :--- | :--- |
| **Solid** | `solid` | Clean architectural obsidian or sunlit alabaster tonal gradient matched to your screen's palette. Zero distraction. |
| **Satin** | `satin` | Bead-blasted anodized solid with a soft directional top sheen and fine tactile micro-grain (opaque, zero blur cost). |
| **Aurora** | `aurora` | Velvety multi-lobe ambient silk mesh woven smoothly from your wallpaper's `primary`, `secondary`, and `tertiary` accents with triangular-PDF dithering (zero 8-bit banding). |
| **Sanded glass** | `matte` | Softly frosted wallpaper under fine sandblasted grain — warm, architectural, zero banding. |
| **Blur** | `clear` | Clean real-time KWin blur of whatever sits behind, open windows included, lightly tinted and grain-free. |
| **Liquid glass** | `liquid` | Islands are clear lenses (`Atom.LiquidGlass`, a native port of [Liquid Glass UI](https://github.com/bilalgursen/liquid-glass)'s material): the wallpaper bends, blurs and splits into colour toward the rims, the scene around them shows in the edges, and popups are frosted liquid cards. The launcher backdrop is single-pass refracting glass. Both read cached screen textures (**0% idle GPU**). |
| **Clear** | `none` | Unfiltered sharp wallpaper with an adaptive contrast veil (launcher) or sleek translucent tint (islands). |

Set them live from the Theme page or the CLI:

```sh
rice.py backdrop solid|satin|aurora|matte|clear|liquid|none
rice.py bar style solid|satin|aurora|matte|clear|liquid|none
```

---

## Screens

- **Every screen gets all of Atom.** When screens are plugged in, unplugged, moved or rescaled, `atom-plasma-displayd` (a user unit that sleeps until KWin or udev reports a change) runs the reconciler. It gives a new screen the main screen's wallpaper, a desk clock, a bar and floating windows.
- **One set of islands, on the screen you're on.** Every screen has a bar, but the islands show on one at a time: the screen the pointer rests on, unless a fullscreen window (a game, a movie) covers it; then the free screen with the most pixels, the nearest on a tie (none at all when every screen is fullscreen). They follow the pointer at once, with a quick fade (`kwin/rice_islands`, a KWin script; hidden bars keep their place, so no window ever resizes). The islands are notches on the screen's bottom edge, rounded only at the top; the launcher jewel and the clock sit flush in the screen's corners. Five of them: the launcher, your Glimpse pins, the meters (enabled AI usage modules + CPU/RAM/GPU rings), the status island (tray apps, system state, tiling, power) and the clock.
- **The bar docks under a window.** When a window is maximized or touches the bar, the islands fuse smoothly over 260 ms into one full-width docked bar that meets the window's edge: gaps fill with the docked floor, corners straighten, and optical glass layers fade gracefully into the floor. When the window lets go, the islands separate again.
- **Bars fit their screen.** When a bar needs more room than its screen has (e.g. moving from a desk monitor to the laptop panel), pinned apps that don't fit fold into a folder tile that opens them in a popup, and come back as soon as there's room.
- **Monitors are known by their EDID** (maker, model, serial), not by connector. A monitor keeps its colours, size and place in your themes when it moves to another port (`./rice.py displays`).
- **Odd arrangements get flagged.** Overlapping or disconnected monitors are flagged with a notification and a one-click fix chip on the Theme page.
- **UI size is standardised.** Each screen gets the size that looks the same from where you sit (calculated from pixel density and viewing distance). The Theme page provides 0.05× tick sliders for Launcher size, Top bar size, and Taskbar size (Automatic per screen or uniform everywhere).

---

## Architecture: Core and modules

Atom is organized into three explicit tiers behind one unified registry (`atom/modules.py`):

1. **Atom Core (Tier 1)** — Always-on desktop shell, pure design system (`qml/Rice/`), morphing sheets & GPU glass shaders (`qml/Atom/`, `pkg/atom-native/`), adaptive OKLab theme engine & EDID display reconciler (`atom/`, `bin/displayd.py`), standalone System Settings host (`pkg/atom-settings/`, `qml/AtomSettings/`), and release/rollback updater (`atom/updater.py`).
2. **Native Modules (Tier 2)** — First-party desktop capabilities woven into Core and managed in **Settings → Atom → Features** (`auto | on | off`): `tiling`, `islands`, `keyboard_lights`, `battery_saver`, `boot_theme`, `login_theme`, `gamekeeper`, `tv_focus`, and `room` (a device-agnostic Smart Room Lighting connector driven by user-local drivers in `~/.config/atom-plasma/room.json`).
3. **Optional & Drop-In Modules (Tier 3)** — Self-contained integrations under `modules/<id>/` (`claude`, `gemini`, `voice`, `update_check`) plus user drop-in modules in `~/.config/atom-plasma/modules/<id>/`, managed in **Theme → Misc Modules** or via `atom modules` (`rice.py modules`). Atom Core never hardcodes or branches on optional module IDs.

Underneath, the rest is KDE's: KWin (the compositor), the session and login manager, KDE Frameworks, the KDE apps, and plasmashell, which hosts Atom's bar widgets.

---

## Optional Modules (Claude, Gemini, Voice, Update Check & Custom Extensions)

Optional AI, voice, and distro integrations live self-contained under `modules/<id>/` and are managed in **Theme → Misc Modules** or via `atom modules`. Turn any module on/off independently without affecting Core — or drop your own custom module (ChatGPT, Grok, Codex, etc.) into `~/.config/atom-plasma/modules/<id>/` (see [modules/README.md](modules/README.md)).

### Claude + Clawd (`modules/claude/`)
The meters island (and the desk clock on one screen via a dynamic desk overlay) hosts **Clawd**, Claude Code's pixel-art creature, alongside Claude's double usage ring and session reset timer. Clawd reflects what Claude Code is doing in real time (typing, thinking, running commands, reading, web search, delegating to subagents, compacting), tires as usage fills, and enjoys thirty seasonal/weather-aware hobbies off duty. On the bar, Clawd hops dynamically between the meters island roof (when space above is clear), inside the island (when occluded by a window), and inside the usage popup when open.

Clawd reads activity from Claude Code hooks (`atom install` wires `~/.claude/settings.json` through `modules/claude/setup.py`) and usage limits from `modules/claude/bin/claude-statusline.sh` + the 5-minute `atom-plasma-claude-usage` timer (`modules/claude/bin/claude-usage.py`). Toggle roof mascot, desk clock mascot, and 80% / 95% alerts individually in **Theme → Misc Modules**.

### Gemini (`modules/gemini/`)
A minimalist Gemini-inspired usage widget sitting right alongside Claude on the meters island (or completely standalone if you don't use Claude):
- **Gemini 4-point star + horizon usage meter** showing your remaining quota and reset countdown (with a full per-model / Flash / Pro quota breakdown popup).
- **Selectable star palette:** switch live between **Gemini gradient** (iridescent violet→blue→cyan) and **4-colour star** (classic Google/Gemini four-point hues).
- **Antigravity gravity waves:** soft organic radial gravitational ripples emit around the star whenever Gemini / Antigravity is actively working — driven event-by-event via Gemini CLI hooks (`modules/gemini/bin/gemini-hook.sh`) and live T3 Code session activity (`modules/gemini/bin/t3-activity.py` watching T3 Code's SQLite WAL via `FileWatch`, 0% idle polling).

### Update Check (`modules/update-check/`)
Daily Arch/CachyOS + CVE update advisor (`modules/update-check/bin/update-check.py` + `atom-plasma-update-check.timer`). Publishes structured update notices to `~/.cache/cachy-update.json` and renders them through the desk clock's generic notice overlay API (works standalone or coordinated with Clawd when both are enabled).

### Voice Agent (`modules/voice/`, off by default)
Call it by name from anywhere (a game, a film, across the room) and talk to your desktop. It answers out loud, keeps
listening a few seconds after each answer so a conversation needs the name only once, checks the system (desktop,
audio, GPU, network, disk, errors, updates), manages windows and monitors via KWin 6, opens apps and YouTube videos,
controls media/volume/brightness/keyboard RGB/room lights, looks at any screen, sets timers, searches the web, and
hands heavy coding/research jobs to T3 Code. Other audio ducks while you talk. `Meta+Alt+J` is push-to-talk.
- **Local speech, on the CPU** (the GPU stays the game's): PipeWire WebRTC echo-cancellation/AGC/noise-suppression
  (`atom-voice aec`), trained neural wake-word models (LiveKit for "hey Jarvis", or local ONNX training on
  openWakeWord embeddings for any custom name via `atom-voice train-wake` / `atom-voice enroll`), Silero VAD,
  Pipecat Smart Turn v3, NVIDIA Parakeet TDT 0.6B v3 offline ASR (25 European languages including EN/ES/PT with
  SentencePiece hotword biasing, ~0.35 s per utterance on CPU), and Kokoro or Supertonic 3 voices. Idle it runs
  only the wake word (~2–3% of one core); the speech models load on wake and unload after ten quiet minutes.
- **Brain:** a Claude Code session on Sonnet 5.5 (or Haiku 5.5), executing multi-step desktop, window, browser,
  media, and device tasks synchronously via first-party MCP tools (`window_control`, `open_app_or_url`,
  `youtube_search`, `desktop_input`, `device_control`, `desktop_action`, `look_at_screen`, `check_system`). Its
  voice rules are in `modules/voice/jarvis.md`; its personality in `~/.config/atom-plasma/voice/persona.md`. Or run
  it on the Anthropic API instead (Theme → Misc Modules → Runs on).
- **Big jobs in T3 Code** (when [T3 Code](https://t3.codes) is installed and open): code changes, fixes, builds and
  long research start as T3 Code threads you can watch and carry on there, each able to orchestrate other harnesses
  ("get Gemini and Claude to review this"). Off, or without T3 Code: hidden Claude Code subagents.
- **Needs** Claude Code, signed in (it runs on your plan), or for the API engine an API key:
  `modules/voice/bin/atom-voice key` (stored encrypted with `systemd-creds`). The first start builds its own Python
  environment and downloads ~1 GB of models (pinned by hash). `atom-voice status | ask "…" | say "…" | wake | stop |
  train-wake | enroll | aec | debug-mic` drive it from a terminal.

---

## The Shell

The bar's widgets are islands, and their panels all open on one morphing sheet per screen: it grows out of the island you clicked, glides smoothly to another island while you move along the bar, and folds back when it closes (`qml/Atom`, hosted by `com.viviatech.shell` on every bar).

- **Launcher** (*Atom's* & *Simplified*, opened via the jewel or `Meta`): minimizes the current screen's windows into their pins and opens under the top band. **Atom's** arranges your apps as orbital rings around a glass core (up/down turns a ring, left/right steps rings, wheel turns, games as banners); **Simplified** presents rows of tiles under a hero banner. Typing searches immediately. The shared **Theme page** puts your live desk map, Wallpapers (sorted by accent hue with mood filters + built-in Wallhaven search), Colours, Saved looks, Launcher, Desktop, Lighting, and Misc Modules all on one screen.
- **Finder** (KRunner replacement): `Alt+Space`, `Alt+F2`, Search key, or typing on the bare desktop opens search on a floating frosted plate over your windows (`Alt+Shift+F2` searches the clipboard).
- **Atom Manager** (bottom-right gear, `F1`, or controller `View`): version & channel updater, `rice.py doctor` health checks with fixes, credits, and machine diagnostics.
- **Power** (power button on the status island or launcher): a circular backdrop ripple (with curved optical meniscus in Liquid glass) spreads across every monitor and presents session actions.
- **Game controller & On-Screen Keyboard** (`bin/pad.py`, `atom-plasma-pad` service): full couch/TV desktop control with D-pad/stick navigation, automatic pause while a game has focus, and a themed on-screen keyboard (`pkg/atom-pad-im` input method supporting full layouts & accents).
- **Atom Settings** (`pkg/atom-settings/`, `qml/AtomSettings/`): standalone C++20/Qt6/KF6 System Settings host that discovers and hosts KDE QML KCMs at runtime via `KQuickConfigModuleLoader`, applies Atom's glass skin (`UrlInterceptor` + generated Union CSS + per-process color scheme), provides explicit Apply/Discard semantics, a custom `DisplayPage`, and Atom's native module pages (`Features`, `Battery saver`, `Controller`).
- **Status island, Notifications & Calendar**: replaces Plasma's system tray with stacked quiet icons, notification beads, a unified Control Center (Wi-Fi, Bluetooth, DND, night light, power profile, battery saver, per-app volume, per-screen brightness, media controls, and the optional user-configured Room connector), toast cards growing out of the status island, holidays + Google Calendar (`bin/agenda.py`), and clipboard history on `Meta+V`.

---

## Native Modules (`Features`)

Each native module supports `auto` (on when the machine has what it needs), `on`, or `off`. Manage them in **Settings → Atom → Features** or with `atom modules mode <id> auto|on|off`, and check status with `atom doctor`:

| Module | What it provides | Auto-enables when |
| --- | --- | --- |
| `tiling` | Per-screen auto-tiling, bar toggle, `Meta+Alt+T` | Krohnkite installed |
| `islands` | Glass island bar layout | Panel Colorizer installed |
| `keyboard_lights` | Keyboard RGB synced to screen accents | ASUS (`asusd`) or Razer keyboard |
| `battery_saver` | Laptop battery refresh-rate & power saver (never degrades Wi-Fi/BT) | Battery present |
| `boot_theme` | Boot menu & splash in the active theme | Limine + Plymouth |
| `login_theme` | Login screen synced to the active theme | Plasma Login Manager |
| `gamekeeper` | Game Keeper: couch/TV controller navigation + themed OSK; Steam games kept tuned (Proton builds, shader caches, per-game profiles; specific changes opt-in) | Writable `/dev/uinput` + `evdev`, or Steam (each part needs its own) |
| `tv_focus` | Single-TV display switch with EDID layout & window snapshot/restore | Always available |
| `room` | Generic Smart Room Lighting connector & UI shell | Local drivers in `~/.config/atom-plasma/room.json` |

---

## Commands

`atom install` links `~/.local/bin/atom` as the canonical CLI (`rice.py` remains 100% compatible as a shim):

```
atom next|prev|random|<image> [--screen focused|all|<output>]   set wallpaper and re-theme from it
atom preset save|load|delete <name>                             saved looks: every screen's wallpaper & colours
atom theme show|set|reset ...                                   hand-picked colours & mood per screen
atom backdrop solid|satin|aurora|matte|clear|liquid|none        launcher & power page backdrop material
atom bar style solid|satin|aurora|matte|clear|liquid|none       taskbar islands & popup sheets material
atom modules list [--tier native|optional|user|all]             inspect tiered modules
atom modules mode <id> auto|on|off | enable|disable|set ...     toggle & configure native or optional modules
atom launcher style simplified|atom | launcher size F           launcher style and scale
atom ui show|set ... | top size F                               taskbar and top bar sizing
atom walls-index                                                index wallpapers (mood, hue, palette)
bin/pad.py status | mode auto|desktop|game                      game controller daemon (atom-plasma-pad.service)
atom tiling toggle|tile|float [--screen ...]                    auto-tiling per screen
atom displays [--fix]                                           monitors, arrangement, sizes
atom install | doctor | setup                                   install, verify, one-time system setup
```

Shortcuts: `Meta` opens the launcher; `Meta+V` clipboard history; `Meta+Alt+N` / `B` next or previous wallpaper; `Meta+Alt+Shift+N` random wallpaper; `Meta+Shift+W` Theme page; `Meta+Alt+T` auto-tiling toggle; `Meta+I` Atom Settings.

---

## Layout of the repo

| Path | What |
| --- | --- |
| `bin/atom`, `rice.py` | Canonical `atom` CLI entrypoint (symlinked to `~/.local/bin/atom`) and backwards-compatible `rice.py` implementation |
| `atom/` | Python engine: unified tiered module registry (`modules.py`), capabilities (`caps.py`), displays & reconciler, OKLab palettes & presets, KDE/KWin/apps theming, bar islands (`panel.py`), updater, install, doctor |
| `modules/` | Self-contained built-in Optional Modules (`claude/`, `gemini/`, `voice/`, `update-check/`), each with its own `module.json`, `setup.py`, and optional `plasmoid/`, `qml/`, `bin/`, `systemd/` plus [modules/README.md](modules/README.md) |
| `bin/` | Core helper scripts for units, widgets, and shortcuts: `atom`, `displayd.py`, `rgb.py`, `pad.py`, `tv-focus.py`, `weather.py`, `agenda.py`, `wallhaven.py`, `battery-saver.py`, `systemsettings` |
| `qml/Rice/` | Pure Design System & generic primitives (`import Rice`): generated `Tokens`, per-screen `RicePalette`, `WatchedJson`, `PortalHost`, `RiceShell`, `BarFit`, colour/motion helpers (`C`, `M`) |
| `qml/Atom/` | Desktop Shell (`import Atom`): switchboard (`Shell`), morphing sheets & optical shaders (`Backdrop`, `LiquidBar`, `Glass`), panels (`Control`, `Calendar`, `Clipboard`, `Room`, …), generic `RoomLight` connector, toasts, power overlay, on-screen keyboard |
| `qml/AtomSettings/` | Standalone System Settings UI, custom `DisplayPage`, Atom native module pages (`AtomFeaturesPage`, `AtomBatteryPage`, `AtomPadPage`), and Kirigami/Union skin components |
| `plasmoids/` | Core Plasma 6 widgets (`com.viviatech.{launcher,glimpse,desk,clock,status,sysstats,session,tiling,shell}`) |
| `lnf/` | Look-and-feel package (`com.viviatech.rice`): splash and logout screens |
| `plasma-style/`, `kwin/`, `templates/`, `shell/` | Plasma Style generator, KWin effects & `rice_islands` script, config templates, shell rice |
| `systemd/` | Core & native module user units (display watcher, updater, keyboard RGB, pad daemon) |
| `pkg/` | Native builds (`atom-native` C++ QML plugin, `atom-settings` C++20/Qt6/KF6 host, `atom-pad-im` Wayland IM) and optional PKGBUILDs |
| `docs/` | Architecture notes ([ARCHITECTURE.md](docs/ARCHITECTURE.md)) and showcase screenshots (`docs/showcase/`) |
| `tests/` | `python3 -m unittest discover -s tests` (golden outputs, 20+ display topologies, module boundary guards, material shaders, offscreen QML tests, `qmllint`) |
| `tools/nested/` | Isolated nested KWin + plasmashell test harness and Atom Settings 57-KCM conformance suite |

User settings live in `~/.config/atom-plasma/settings.json` (overriding `settings.default.json`). State lives in `~/.local/state/rice/` and caches in `~/.cache/rice/`.

## Contributing

How the parts fit together is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); setting up, testing changes safely, and conventions are in [CONTRIBUTING.md](CONTRIBUTING.md). Tests run on every push (`.github/workflows/tests.yml`).

## License

GPL-3.0-or-later (see `LICENSE`). The KWin effects in `kwin/` are adapted from KWin's own Scale and Fading popups effects (GPL-2.0-or-later), and `pkg/` patches GPL projects (KDE-Rounded-Corners, BlueZ).
