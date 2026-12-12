# Changelog

## Unreleased

**Liquid glass**
- The Liquid glass island style has a new material, ported from Liquid Glass UI: the islands are clear
  lenses that bend, blur and split the wallpaper into colour toward their rims and catch the scene around
  them in their edges; the launcher's jewel is tinted glass; popups are frosted liquid cards.
- Developers: it is one QML type, `LiquidGlass` in `import Atom`, with lens, card and tinted materials;
  `tools/glass/preview.py` shows it over a screen's wallpaper.

**Selectors**
- The highlight that marks the focus is snappier: it no longer slides from item to item, it fades in where it
  lands while the old one fades out round its own item. On the Theme page, Atom Manager, Games and in Atom Settings.
- The sliding one is still there as "Glide": pick either on the Theme page (Launcher, then Selector, where each
  card shows its style moving) or with `rice.py selector glide`.
- Selectors are styles anyone can make: a folder in `~/.config/atom-plasma/selectors/` with a `Motion.qml` (and
  optionally a `Mark.qml` for its own look). How: `qml/Rice/selectors/README.md`.
- Fixed: on some screen sizes (the 1440p here) the Theme page's wallpaper grid drew one tile fewer per row than
  the highlight walked, so the highlight landed on empty space.
- Fixed: on Games, the banners after the eleventh stayed see-through, as if disabled.

**A lighter shell**
- Less memory and much less video memory, most of all on large screens: each shell window now gets a small
  texture atlas instead of one as big as its screen, and the panel and top-switcher windows exist only on the
  screens where you can use them (the pointer's, the bar's, the focused window's).
- plasmashell keeps less freed memory to itself. Apps you start from it are not affected.
- Fixed: with the other screens off (TV focus, a monitor unplugged), their desk clocks piled up on the screen
  that was left.

**Game Keeper** (Atom's games package: the controller, and Steam games kept tuned)
- Game Keeper, which kept Steam/Proton games tuned on its own, is now part of Atom, together with the
  controller: Settings › Atom › Game Keeper (was Controller) holds both. Its new "Steam games" section:
  - Watching, on for everyone: notifications, driver changes (shaders compile again), and Steam's NVIDIA
    shader cache, which breaks past 4 GiB (Game Keeper says so and gives the games handed over their own cache).
  - Opt-in: keep DW-Proton up to date (the build before stays as "DW-Proton Previous"), and a bigger NVIDIA
    shader cache that is never pruned.
  - Games handed over (`gamekeeper adopt <appid>`): performance mode, a session log (`gamekeeper report`), an
    fps log; each game listed with its last session and its cache.
- The module's id is now `gamekeeper` (`gamepad` in settings.json still counts). Its parts start only where
  they can work: the controller with `/dev/uinput`, the tuning with Steam.

**Controller**
- Settings, Game Keeper explains the controller: a card on top for View + Menu (held a second: switch between the
  game and the desktop) and what every button does on the desktop, in a game, on the on-screen keyboard and in
  the launcher. Searching Settings for "frozen" or "buttons" finds it.
- View + Menu now switches only the window in front, until it closes: a game's launcher can have the pointer
  and the game it starts still gets the controller.
- Fixed: switching back to the game with View + Menu kept game mode on for good, so the desktop after the game
  had a dead controller.
- Fixed: a game could keep View and Menu pressed after the switch (the controller was taken while they were
  still down). Holding them while the launcher was open no longer leaves a half-held switch behind.
- The Controller mode picked in Settings now survives a restart of the controller service.

## 1.2.1 (2026-12-07)

**Voice Agent: hearing**
- A custom name can now have its own trained wake word, made on your machine (`atom-voice train-wake`, or
  `atom-voice enroll` to add recordings of your own voice). Without one it listens as before.
- New speech recognition (NVIDIA Parakeet, downloaded once at the next start): faster, and better at English,
  Spanish and Portuguese, including app names.
- Echo cancellation and automatic gain for the microphone (`atom-voice aec on`, or turn the module off and on).

**Voice Agent: doing things**
- Multi-step requests are done right there, with its own tools for windows and screens, apps, YouTube, the
  keyboard, brightness, keyboard lights and room lights. Sonnet is now the default brain.
- It no longer drops a request because someone kept talking nearby, or forgets the conversation a minute after a
  longer task.
- It answers in one language per reply, and never types into a terminal.

## 1.2.0 (2026-12-07)

**Atom Desktop**
- Atom Plasma is now Atom Desktop: a desktop shell built on KDE Plasma. The new name says what Atom is and drops
  "Plasma", which is KDE's own product name. Nothing moves on your machine: same folder, same `rice.py`, same
  settings. The repository is now github.com/ViviaTech/atom-desktop (old links forward) and the website
  viviatechnologies.com/atom.
- The `atom` command: `atom doctor`, `atom random`, `atom displays`... the same commands as `rice.py`.
- Modules come in three tiers: Core; Native (controller, TV focus, tiling, battery saver, keyboard lights, boot and
  login theme, room) and Optional (Claude, Gemini, Voice Agent, update check), plus your own drop-ins in
  `~/.config/atom-plasma/modules/`.

**Atom Settings (new)**
- System Settings in Atom's glass: KDE's own settings pages in an Atom window, Atom's pages first, an explicit
  Apply with a confirmation when you leave unsaved changes, and a new Displays page (drag the screens on a desk
  map; a change reverts by itself after 15 seconds unless you keep it).

**TV focus mode (new)**
- `tv-focus on` keeps only the TV lit and tucks the other screens' windows away; `tv-focus off` brings back the
  exact layout and every window. Unplugging the TV brings the desk screens back by themselves.

**Voice Agent (new module, off by default)**
- "Hey Jarvis" from anywhere: a spoken assistant that checks the system, controls media, volume, and TV focus mode
  (`tv_focus_status`, `tv_focus_on` with spoken confirmation, `tv_focus_off`), looks at the screen, sets timers,
  searches the web and does anything Claude Code can, because it runs as a Claude Code session (on your Claude plan;
  the Anthropic API is an option). It talks like Claude, in a sentence or so, sends lookups to a Haiku subagent in the
  background ("One moment." … "Ran 477, all good."), and asks "Sonnet or Opus?" before real work. With T3 Code
  installed, real work runs as T3 Code threads you can watch there, which can bring in other agents (Gemini, Codex);
  it tells you how they went. After each answer it keeps listening a few seconds, so a conversation needs the name
  once. Turn it on in Theme → Misc Modules.
- Speech runs locally on the CPU (wake word, turn detection, Nemotron streaming speech recognition, Kokoro and
  Supertonic voices in English, Portuguese and Spanish). Idle, only the wake word runs; the big models load on
  demand and unload after ten quiet minutes.
- A light in the top strip while you talk with it: when it hears its name, two sparks run in from the corners and
  a fine filament lights in the middle of the strip. Your voice ripples its strands in toward the centre, its own
  voice ripples them out (in its own colour), they twist slowly while it thinks, and after an answer the line burns
  down like a fuse while it waits for your reply. It lives inside the strip's black, so it reads on any wallpaper;
  nothing shows (or runs) the rest of the time. Turn it off with the module's "Light in the top strip" option.
- Modules can now put their own component in the top strip (`ui.top_qml` in module.json).
- It answers to its name the way people really say it, in English, Spanish or Portuguese: a slightly off
  pronunciation, or a name the recognizer wrote a little wrong ("New Trino", "Nutrino", "Neutrinho"), still wakes it
  and is cut from your request, while ordinary words that merely look alike don't.
- After its name, it checks that what followed sounds like a request for it. Noise, a recognizer that wrote the wrong
  alphabet, a story that mentions its name, or something said to someone else ("Hey Marco, ...") is ignored, with its
  usual soft closing tone. Turn the check off with the module's "Ignore other talk" option.

**Fixes**
- Switching between long sections of the Theme page no longer crashes the desktop.
- The Atom launcher's size slider scales the whole layout evenly.
- KWin scripts now reload through a content-hashed runtime staging path so KWin's QML cache never keeps running an
  older `rice_islands` script in memory (preventing duplicate Clawd overlays across monitors after updates or
  reinstalls); `atom doctor` checks that `rice_islands` reaches `plasmashell`, and the updater reloads KWin scripts
  and restarts active Atom user services automatically.

**Battery saver**
- It works only on battery: its switch in the launcher and the control center shows only while the charger is
  unplugged, and it can't be turned on while plugged in.
- Turning it off (or plugging the charger back in) now always brings the laptop screen's refresh rate back, even
  when the panel came back on another connector (eDP-1 / eDP-2 with the GPU mode) or the lid was closed at the
  time. Ending it on the charger is the display watcher's job now, so it works without the launcher.
- It slows only the laptop's own screen; external monitors keep their refresh rate.
- Plugging the charger back in restores the power profile from before too, unless Plasma's power settings set
  one for the charger.
- Power saving never costs connectivity: the saver leaves Wi-Fi and Bluetooth alone, and `rice.py doctor` warns
  when a Wi-Fi card's power save is on (it stalls the link for seconds on phone hotspots).

**Clawd**
- Unbound Clawd (on by default): the bar's Clawd draws on his own layer above the bar and the windows, so his
  hat, what he holds over his head and his hops are no longer cut off by the bar's top edge. On the island's
  roof nothing is cut off any more either.
- Three new options for the Claude module (Theme → Misc Modules), all applied live: Little Clawd (Clawd's seat in
  the bar; off, he shows only on the roof and in the popup), Claude usage (the double ring and the reset
  countdown; off, the island is just Clawd's seat and he hops straight up from it onto the roof), and Unbound
  Clawd. With both Little Clawd and Claude usage off, the widget leaves the bar.

**Room**
- Room is now a generic, device-agnostic Smart Room Lighting connector driven by user-local drivers in
  `~/.config/atom-plasma/room.json` (zero hardware drivers ship in Atom; it stays completely idle and hidden when
  unconfigured).
- The Room panel drives an auxiliary pixel screen next to the lamp: switch, brightness, and what it shows (the
  library's animations, playing as thumbnails, or its clock), with a way into the driver's pixel studio. The LED strip
  shows only when the driver exposes one (`strip.enabled`). The control center and the status island include the
  screen (All on/off, wheel dimming).

**Update check**
- Updates are graded on three levels instead of "very important or nothing": recommended (Clawd's bubble only),
  important (a notification) and URGENT (a notification that stays). URGENT means a high or critical security
  fix (CVSS 7.0+) or a hole exploited in the wild, and every CVE is checked against NVD and CISA's list of
  exploited holes, not taken on Claude's word.
- It now notices when updates pile up: 10+ days since the last full update or 200+ waiting is recommended,
  30+ days important, and a partial upgrade (packages installed against newer repos without the rest) is
  flagged too. It reminds you once a week and goes away after a full update.
- Many more packages get their changelog and security advisories looked up: media and image libraries,
  compression and archive tools, interpreters, network services, and browser engines.
- The notice keeps every open finding, the highest one first, and a finding raised to a higher level shows
  again. The bar's card and the desk bubble are coloured by level.
- Clawd points the update out, more the more it matters. Its badge takes the level's colour (green, orange,
  red with a shield). Important: when it comes, Clawd notices and points at it; now and then the badge's arrow
  climbs and Clawd glances at it. URGENT: Clawd jumps with a "!", then taps the badge twice and looks at you;
  the badge pings (a hop and a ring going out) every few seconds, and Clawd taps it again about every 40 s. On
  the desktop it taps the bubble beside it, which swells a little (and sends out a red ring when urgent).

## 1.1.5 (2026-12-02)

**Fixes**
- Theme → Desktop: screens with their own pinned taskbar size (`displays.<id>.size`) now show and edit that
  size directly on the Taskbar size slider via a **This screen** toggle (turning it off returns the screen to
  the global slider and Automatic sizing).
- KRunner in Atom's launcher style (`Alt+Space`, `Alt+F2`, typing on the desktop) opens a standalone floating
  glass finder over your open windows instead of popping up the full fullscreen launcher; open windows and the
  taskbar stay visible, and clicking outside or pressing Esc closes it.
- Atom's in-launcher search cursor (`|`) sits tightly against the typed query instead of drifting ~3 spaces to
  the right, stays solid while typing, and clips long queries inside the pill.
- Searched app icons in Atom's search ring and KRunner finder now render at full crisp size (disabling
  `Kirigami.Icon` size-snapping and sizing the single search ring for its own reach with dock magnification,
  also clearing the `Results` label overlap).

## 1.1.4 (2026-11-29)

**Fixes**
- The tiling button on the status island works again (a click did nothing since 1.1.2; Meta+Alt+T still worked).
- With the Liquid or Aurora bar, a maximized window docked the bar but left the islands' glass up over the
  docked floor: the glass now follows the look the bar actually has (touching or maximized).
- Clawd no longer floats a few pixels over the bar after jumping onto its roof while the bar was docked: he
  stands on the island's current top and moves with it as the bar's looks morph.

## 1.1.3 (2026-11-29)

**Launcher**
- Scrolling over the launcher pill on the bar no longer changes the wallpaper: stray scrolls added up and
  changed it seemingly at random. Wallpapers stay one step away in the launcher's Wallpapers page and Meta+Alt+N/B/R.

## 1.1.2 (2026-11-25)

**Surfaces & Materials**
- Unified 7-material library across both the launcher / power backdrop and the taskbar islands + morphing popup sheets:
  Solid, Satin (bead-blasted anodized solid with micro-grain), Aurora (single-pass GPU velvet palette silk mesh with
  zero banding), Sanded glass (frosted wallpaper with fine grain), Blur (clean live KWin blur), Liquid glass
  (single-pass GPU Snell's-law refraction, Cauchy chromatic dispersion, curved bevels and Schlick Fresnel highlights at
  0% idle GPU), and Clear.
- Redesigned Theme Page Launcher and Desktop material galleries as 4×2 grids with live miniature previews (accurate
  bottom-flush notch islands and live GPU shader previews).

**Misc Modules (Claude & Gemini)**
- Added standalone Misc Modules (`Theme → Misc Modules`, `rice.py modules`, `~/.config/atom-plasma/modules/`) so
  optional widgets can be toggled and configured independently or extended with custom user modules.
- Factored Claude + Clawd into an independent module with per-feature toggles (roof mascot, desk clock mascot,
  80% / 95% alerts) and reduced idle popup refresh rate to eliminate 1 Hz bar flicker.
- Added the Gemini usage module (`com.viviatech.geminiusage`): horizon usage meter, selectable Gemini gradient or
  4-colour star, and live event-driven Antigravity gravity waves driven by Gemini CLI hooks (`bin/gemini-hook.sh`, with
  Python fallback when `jq` is absent) and T3 Code session activity (`bin/t3-activity.py`).

**Performance & Fixes**
- Faster launcher and login: warmed launcher stage, shared data fetches, and pre-blurred frost splash.
- Fixed Theme Page focus lens viewport clamping and scroll/drag stability, per-screen palette/bar sync on preset load,
  and taskbar island docking behavior when occluded by maximized windows.
- Moved update-check notices to their own cache file (`cachy-update.json`).

## 1.1.1 (2026-11-23)

**Launcher**
- Atom's rings are continuous across every page (Home, Apps and Search): apps rest directly on the arcs without
  cutout gaps, and the Apps ring uses 16 slots with clear ring-label spacing above the lens and its orbiting dot.
- Light themes keep game art vivid instead of washing it white, with a soft dark shadow on game logos and readable
  top-bar / Library chips over dark artwork.
- Input hints now stay strictly matched to the input in use across the shared Theme page and Atom Manager (no pad
  glyphs or hardcoded "A" / "X" text on keyboard or pointer; hints fade out for the pointer; `F10` is hidden during
  search; the top bar clears its active tab highlight while searching).
- Atom Manager no longer shows a placeholder "up to date" subtitle while its initial status is still loading.
- Fixed an intermittent focus race when opening the launcher with `Meta` where Plasma's collapsing applet popup
  could drop keyboard focus, and fixed the power overlay's ripple origin on monitors offset from `(0, 0)`.

**Updater and Atom Manager**
- Fresh installs with `ATOM_CHANNEL=beta` or `alpha` now persist the chosen channel in settings.
- Backups drop their temporary stash after anchoring it on the `backup/*-changes` branch and rollback applies that
  commit directly, leaving the user's own git stashes untouched.
- Plugin builds query `makepkg --packagelist` (supporting custom `PKGDEST` / `PKGEXT`) and skip `-debug` packages;
  AUR installs properly quote package names and report failures cleanly; command error messages format as plain text.

## 1.1.0 (2026-11-23)

**Atom Manager** (the launcher's settings page, the same in both styles)
- A gear at the launcher's bottom right (or F1, or a pad's View) opens it: who it is (the version, whether it's up
  to date) and four sections. Updates: Check now asks GitHub (read-only: nothing on your desktop changes), what's
  new from the changelog. Health: `rice.py doctor`'s checks, what to fix first (A copies the fix). Credits: the
  people in the history and every project the rice stands on, with the version you have (A opens its page). This
  machine: what a bug report needs, the features on here, Copy for a bug report, Report an issue.
- A dot on the gear while an update waits; a "Critical update!" banner beside it while a security fix waits.
- `rice.py manager [check|doctor]` gives it all as JSON (atom/manager.py).

**Updates and install** (`atom/updater.py`, `install.sh`)
- Releases are git tags on three channels: stable (`1.2.0`, fixes `1.2.1`), beta (`1.3.0-beta.1`), alpha
  (`1.3.0-alpha.4`); pick one in Atom Manager. A tag marked `Critical: yes` puts up the banner and a
  notification that stays until it's answered.
- Atom Manager looks once a day and says so in a notification. Update: your build is kept as a backup branch,
  the new version's needs are checked first (its Plasma range, Wayland), missing packages are installed (one
  password prompt; AUR ones in a terminal), compiled parts are rebuilt, the shell restarts, and if it doesn't
  come back everything goes back as it was. Progress shows live in Atom Manager.
- A build with changes of its own asks first ("Your Atom build seems custom..."); a developer copy (any branch
  but `atom-release`) is never touched unless you switch it to releases.
- `install.sh`: a one-line install for a new machine (checks the system, installs what's missing, the newest
  release on your channel). `rice.py release VERSION [--critical SUMMARY]` cuts a release for maintainers.

**Launcher, polished** (both styles where it applies)
- Atom's rings are drawn in one pass on the GPU, with the same soft gap round every icon on every page and screen;
  turning them and sweeping the pointer draws every frame at 144 Hz again (plasmashell's CPU for the same moves:
  4.2 s -> 2.6 s). The highlight glides on springs straight to its item; the pointer picks at once.
- The launcher's jewel (and the rings' gaps) no longer go blank after it has rested (a Qt Shape bug, worked round in
  WindowRest).
- Hints only for what you're using: the pad's buttons, the keys, or nothing for the pointer; it opens in the look of
  what opened it. Atom's top bar (search, Theme, power, the pages) is reachable with F10, the pad's Menu, or Up.
- Pages in the order Home, Apps, Games; moving to another screen keeps the page, its focus and the search.
- Games: as many columns and rows as fit, sized by the launcher's size. A game's art is shown whole (never zoomed
  or cropped), fading in and out; sharp on the Games page.

**Theme page, redesigned** (the same page in both launcher styles; designed in the Atom lab)
- Everything on one screen, nothing folded away. On the left, two panels of one kind: the screen you're
  editing (your desk to scale, the one you edit framed in the accent, "All screens" beside it) with its
  Wallpapers and Colours, then Everywhere (Saved looks, Launcher, Desktop, Lighting), each showing its
  value now. On the right, the section, whole.
- Wallpapers: a grid of every one, sorted by the accent it would give (a dot says which), filtered by mood,
  badged with the screens it's on. The one in focus previews on the desk map and on the whole page (its
  picture and its palette). Shuffle, the folder and finding more online sit in the header.
- Colours: the moods as pictures of what they make from the screen's hue, the three accents (the colour
  editor opens at a swatch), back to the wallpaper's, and intensity. Saved looks: each as its desk in
  miniature, plus this desk to save. Launcher and Desktop: every style as a picture over your wallpaper,
  sizes as tick sliders. Lighting: both keyboards side by side, each with its keys as they shine.
- Find more online: wallhaven inside the page. Describe what you'd like (or pick a recent search or an idea);
  the results are shaped for the screen you're editing and leave out what you have. Nothing is downloaded until
  you pick one: A adds it to your wallpapers, A again sets it. More brings the next ones. (`wallhaven.py
  --browse` / `--get`.) The old detailed theme panels are gone.
- One focus ring glides over it all: arrows or a pad's D-pad move it, A applies, B goes back to the sections
  and then out, LB/RB step the sections, PgUp/PgDn the screen, Y shuffles, X opens a look's or an accent's
  options. The pointer takes the focus where it rests.

**Bar**
- Docked (a window maximized or touching it), the islands fill the floor to its top: the launcher's jewel no
  longer stops short of it, and the icons sit in the floor's middle. The pins keep their size.

**Launcher styles** (new: settings `launcher.style`, `rice.py launcher style NAME`)
- Two launchers, each its own code: **Simplified** (the rows under a hero, as before; the default) and
  **Atom's** (new): your apps as an atom. Rings round a glass core that shows what has the focus: Pinned,
  Play (games with their art) and Recent on Home; categories, their apps and the app's own actions on Apps;
  a grid of Steam banners with play time and the library's buttons on Games; search as one ring of matches.
  Its Theme page is a dial of sections: your wallpapers as a colour wheel (one ring per mood, each where
  its colour is; the page wears the one you're on), sizes as gauges, choices as rings of options.
- Only the chosen style is loaded; a new choice applies the next time the launcher opens, and a style that
  fails to load falls back to Simplified. Any `ui/styles/NAME/Stage.qml` is a style.
- Simplified's top got the new look: the pages as words with a beam of accent light, a search field,
  plain theme and power buttons, the time with the date, on a gradient from the top edge.
- `rice.py walls-index`: every wallpaper's mood, hue and palette (for the colour wheel), cached.
- `rice.py launcher-data` now carries Steam's play time and last session for each game.

**Game controller** (new: `bin/pad.py`, `atom-plasma-pad.service`, feature `gamepad`)
- A controller drives the desktop: the left stick is the pointer, the right one scrolls, the D-pad and the
  buttons are the keys apps understand, Guide opens the launcher, View every window. Games get the
  controller to themselves.
- An on-screen keyboard (Atom Keyboard, on each screen's sheet) in the screen's palette: the active layout's
  keys from XKB, accented letters, typed as real key presses. It comes up on its own for a text field the
  controller clicked, drags out of the way by its bare parts (never from a key), and View sends it to the
  top of the screen and back.
- Atom Pad's input method (`pkg/atom-pad-im`, a small C program KWin starts as its input method): characters
  the layout can't type (accents on a US layout) go straight into the focused field. Where an app has no
  text-input support, the clipboard still carries them (and gets its own back).
- The launcher reads an Xbox controller's X and Y by their place (X opened the Theme page, Y the menu).

**Launcher**
- A left click on empty space no longer closes it (a missed tile did); a right click still does.

**Theme page**
- Hovering from one wallpaper to the next fades straight between them (it cut back to the wallpaper in use
  first), each one once its picture has loaded; items that show the same picture (colours, sizes) leave it
  alone.
- Every group is closed whenever the page opens, and it opens on what's in use. Your themes sit above the
  groups; the Taskbar group lives inside Desktop.
- Sizes are sliders in steps of 0.05, from 0.80× to 1.80×: the launcher's, and the top bar's, which now has a
  size of its own (it followed the taskbar's; `rice.py top size F`, settings `top.size`); the taskbar's size
  moved into the Taskbar group.
- "Blur style" is now "Backdrop style", with a fourth style, *Noisy only*: the sharp wallpaper under the
  grain (`rice.py backdrop matte|clear|noise|none`; `rice.py blur` still works). Settings move from
  `blur.style` to `backdrop.style` and from `ui.top` to `top.size` on their own (state version 3).

**CI**
- The test job installs libplasma (for qmllint) and the iCal libraries (for the calendar test).

## 1.0.0 (2026-11-15)

The first release: a KDE Plasma 6.8 (Wayland) desktop themed from its wallpapers, with its own shell.

**Theme engine** (`rice.py`, `atom/`)
- Palettes from each wallpaper (OKLab analysis, five moods), applied to KDE, the Plasma Style, KWin's borders,
  terminals, VS Code, Zen, btop, MangoHud, fastfetch, the boot surface, the login screen and RGB keyboards.
- Every screen gets the whole rice when screens come and go (`atom-plasma-displayd`), at a size worked out
  from each monitor's pixel density and viewing distance. Themes (presets) follow monitors between setups.

**Shell** (`qml/Atom`, `pkg/atom-native`, `plasmoids/`, `kwin/`)
- A bar of glass islands that shows on one screen at a time and docks under maximized windows.
- Atom Home: a full-screen launcher with Home, Games, Apps and a Theme page, driven by keyboard, pointer or a
  game controller; its search replaces KRunner.
- A status island with the tray, a control center, notifications by app, the clipboard history, a calendar
  with your Google Calendar, a power page, Glimpse (the task strip), desk widgets and room lights.
- Clawd, Claude Code's creature, on the bar and the desk, fed by Claude Code's hooks and status line.

**For contributors**
- `docs/ARCHITECTURE.md` and `CONTRIBUTING.md`; tests for the engine (golden outputs), QML run offscreen, a
  qmllint pass, the game controller (opt-in), and nested KWin sessions for the shell (`tools/nested/`).
- `rice.py install` sets everything up and migrates older setups (the programs moved to `bin/`, Clawd's
  hooks); `rice.py doctor` checks it.
