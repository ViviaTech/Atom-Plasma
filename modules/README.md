# Atom Modules & Connectors

Atom organizes desktop capabilities into three tiers behind one unified registry ([atom/modules.py](../atom/modules.py)):

1. **Native modules (`tier: "native"`)** — first-party core desktop capabilities woven into Atom Core (`tiling`, `islands`, `keyboard_lights`, `battery_saver`, `boot_theme`, `login_theme`, `gamepad`, `tv_focus`, and the generic `room` lighting connector). Managed in **Settings → Atom → Features** (`auto | on | off`).
2. **Built-in optional modules (`tier: "optional"`)** — self-contained extensions in `<repo>/modules/<id>/module.json` (`claude`, `gemini`, `voice`, `update_check`). Atom Core never hardcodes or branches on optional module IDs.
3. **User drop-in modules (`tier: "user"`)** — standalone third-party modules in `~/.config/atom-plasma/modules/<id>/module.json` (ChatGPT, Grok, Codex, custom widgets, etc.), managed alongside built-in optional modules in **Theme → Misc Modules**.

## CLI

```bash
atom modules list [--tier native|optional|user|all]
atom modules enable|disable|toggle <id>
atom modules mode <id> auto|on|off
atom modules set <id> <key> <value>
```

(`rice.py modules ...` remains 100% compatible.)

## Writing a Standalone Optional / Drop-In Module

Create `~/.config/atom-plasma/modules/<id>/` with:

- **`module.json`** — manifest describing the module, its capability probes, plasmoid, QML modules, systemd units, lifecycle hooks, desk overlay, and declarative config schema rendered automatically in **Theme → Misc Modules**:
  ```json
  {
    "id": "chatgpt",
    "name": "ChatGPT",
    "subtitle": "Codex usage meter",
    "icon": "bolt",
    "accent": "#10a37f",
    "bar_slot": "meters",
    "order": 30,
    "plasmoid": "com.user.chatgptusage",
    "portal_kind": "chatgpt",
    "capabilities": [],
    "systemd": ["my-chatgpt-usage.timer"],
    "systemd_inactive": ["my-chatgpt-usage.service"],
    "setup": "setup.py",
    "lifecycle": ["enable", "disable", "install", "doctor"],
    "ui": {
      "desk_clock_qml": "qml/MyModule/DeskOverlay.qml"
    },
    "config": [
      { "key": "alerts", "label": "80% / 95% alerts", "type": "bool", "default": true }
    ]
  }
  ```
- **Optional `plasmoid/` folder** (`metadata.json` + `contents/ui/main.qml`) — symlinked automatically by `atom install` to `~/.local/share/plasma/plasmoids/<plasmoid>`.
- **Optional `qml/<ModuleUri>/` folder** (containing a `qmldir` file) — symlinked automatically by `atom install` to `~/.local/lib/qt6/qml/<ModuleUri>` so your plasmoid or desk overlay can `import <ModuleUri>`.
- **Optional `systemd/` folder** (`*.service`, `*.timer`) — symlinked automatically to `~/.config/systemd/user/`. Units listed in `systemd_inactive` are timer/udev-triggered units that `atom doctor` checks as linked without requiring them to stay continuously active.
- **Optional `setup` script** (`lifecycle` defaults to `["enable", "disable"]`; opt into `"install"` and `"doctor"` to integrate with `atom install [--dry-run]` and `atom doctor`):
  - `enable` / `disable` — apply or remove external hooks/shortcuts idempotently.
  - `install [--dry]` — print JSON `{"done": [...], "blocked": [...], "notes": [...], "rewritten": [...]}`.
  - `doctor` — print JSON `[{"ok": true, "what": "...", "fix": "..."}]`.
- **Optional `ui.desk_clock_qml`** — relative path to a QML component loaded dynamically on the desk clock (`com.viviatech.desk` `ClockWindow.qml`). Receives `clockWindow`, `pal`, `ui`, `scale`, `deskMode`, `screenName`, and `moduleId` bindings; may register transient desk notices via `clockWindow.setNotice(id, { text, color, onClick })` / `clockWindow.clearNotice(id)`.
- **Optional `ui.control_tile`** — `{label, icon, off_icon, on_sub, off_sub}`: a quick toggle in the Control Center (the status island's panel) that turns the whole module on or off, as `rice.py modules enable|disable <id>` does (its units start and stop with it, so switching it off frees what it holds). Listed in each screen palette's `_control.tiles` (rewritten on the next theme run); the tile reads the live mode through `Atom.Prefs`. Example: the voice module.
- **Optional `ui.top_qml`** — relative path to a QML component the top strip (Glimpse's resting band, one per screen) lays over its bezel while the module is on (read live through `Atom.Prefs`; listed in each screen palette's `_top.overlays`, rewritten on the next theme run). Its root is an `Item` the strip sizes to the screen's width × the strip's height; it may declare `screenObj`, `stripH` (the strip's height) and `pal` (the screen's `RicePalette`). It hides with the band (under the opened shelf and fullscreen windows) and should draw nothing while it has nothing to show. Example: the voice module's light, `modules/voice/qml/AtomVoice/Horizon.qml`.
- **In your QML plasmoid:**
  - Read live mode, toggle & options via `Atom.Prefs`: `Prefs.moduleEnabled("chatgpt", true)`, `Prefs.moduleMode("chatgpt")`, and `Prefs.moduleOpt("chatgpt", "alerts", true)`.
  - Collapse cleanly when disabled by setting `Plasmoid.status: moduleOn ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.HiddenStatus` and `Layout.preferredWidth: moduleOn ? ... : 0`.
  - Use `Rice.PortalHost { widget: root; kind: "chatgpt"; screenName: root.myScreenName; popup: root.popup }` — `Atom.Shell` auto-registers any portal `kind` on its morphing glass sheet (or call `Shell.registerPanel(kind, url)` for custom sheet QML).

---

## Native Room Lighting Connector (`~/.config/atom-plasma/room.json`)

Atom's native `room` module ships **only** a device-agnostic lighting connector (`qml/Atom/RoomLight.qml`) and UI shell (`qml/Atom/panels/Room.qml`, Control Center room rows, status island button). Hardware-specific lamp, strip, or display drivers are user-local services outside this repository.

When `~/.config/atom-plasma/room.json` is absent or empty (or `room` is set to `off` in Settings), `RoomLight` runs zero timers, makes zero HTTP requests, and hides every Room control across the desktop.

To connect your own local HTTP lighting driver(s), create `~/.config/atom-plasma/room.json` (watched live via inotify):

```json
{
  "version": 1,
  "title": "Room",
  "drivers": [
    {
      "kind": "lamp",
      "protocol": "lamp_http_v1",
      "baseUrl": "http://127.0.0.1:PORT",
      "header": "X-Atom-Room",
      "label": "Desk lamp",
      "shortLabel": "Lamp",
      "icon": "light",
      "offIcon": "light_off",
      "kelvinMin": 1700,
      "kelvinMax": 6500
    },
    {
      "kind": "hub",
      "protocol": "room_hub_v1",
      "baseUrl": "http://127.0.0.1:PORT",
      "header": "X-Atom-Room",
      "strip": {
        "label": "Accent strip",
        "shortLabel": "Strip",
        "icon": "wb_iridescent",
        "kelvinMin": 2000,
        "kelvinMax": 6500,
        "calibratePath": "/calibrate"
      },
      "display": {
        "label": "Auxiliary display",
        "shortLabel": "Display",
        "icon": "grid_view",
        "studioPath": "/studio",
        "studioLabel": "Open studio"
      },
      "lights": [
        {
          "id": "mic",
          "label": "Mic light",
          "shortLabel": "Mic",
          "icon": "mic",
          "swatches": ["#ff1a1a", "#ffb000", "#33e07a", "#3a6bff"],
          "effects": [
            { "id": "solid", "text": "Steady", "colour": true },
            { "id": "cycle", "text": "Rainbow", "colour": false }
          ]
        }
      ]
    }
  ]
}
```

### Supported Local Driver Protocols
- **`lamp_http_v1`**:
  - `GET /state` → `{ power, bright, mode ("white"|"colour"|"night"), ct, hue, sat, rgb, scene, flow: { name, speed, level } | null, online?, error? }`
  - `POST /set` (with configured request `header: "1"`) → accepts `{ power: "on"|"off" }`, `{ bright, fade }`, `{ ct, fade }`, `{ hsv: [h, s], fade }`, `{ scene }`, `{ flow, speed }`, or `{ stop: true }`; returns updated state JSON.
- **`room_hub_v1`**:
  - `GET /api/state` → `{ home, strip: { enabled, on, mode, color, kelvin, bright, status, error, stuck? }, sync: { on, screen, vivid, screens, colours, problem }, screen?: { on, bright, flip, status, progress, error, show } }`
  - `POST /api/strip`, `/api/sync`, `/api/sync/apply`, `/api/screen`, `/api/wake`, `/api/reset` (with configured request `header: "1"`).
  - Optional extra lights (`lights` in the hub's room.json entry; each gets its own Room panel column and a Control Center level): `/api/state` answers `lights: { <id>: { enabled, on, mode, color, bright (1-100), speed (1-100), status ("ok"|"starting"|"unplugged"|"error"), error } }`; `POST /api/lights/<id>` takes any of `{ on: true|false|"toggle", bright, color, mode, speed }` (a look also switches it on). An effect's `colour: false` means it ignores the picked colour (the hue field rests).
  - Optional `GET /api/screen/items` → `{ items: [{ id, name, frames, ms, updated }] }` with previews at `/api/screen/items/<id>.gif?v=<updated>`.
