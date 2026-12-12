"""Unified tiered module registry for Atom.

Three-tier module model:
  1. Native modules (`tier: "native"`): first-party core desktop capabilities woven into
     Atom Core (gamekeeper, tv_focus, tiling, islands, battery_saver, keyboard_lights,
     boot_theme, login_theme, room), auto-enabled from hardware/software capabilities.
  2. Built-in optional modules (`tier: "optional"`): self-contained integrations under
     `<repo>/modules/<id>/module.json`.
  3. User drop-in modules (`tier: "user"`): standalone third-party modules under
     `~/.config/atom-plasma/modules/<id>/module.json`.

Every module shares one contract: tri-state `mode` (`auto | on | off`), capability probes,
declarative config `schema`, `systemd` units (each may need its own capabilities: `unit_needs`
{unit: [capability, ...]}, a unit whose needs this machine lacks is never enabled), lifecycle `setup` hooks (`enable`, `disable`,
`install`, `doctor`), and UI extension metadata (`bar_slot`, `portal_kind`, `desk`, `ui`).
Atom Core never hardcodes or branches on optional module IDs.
"""
import json
import sys
from pathlib import Path

from . import caps, util
from .util import HOME, ROOT

TIERS = ("native", "optional", "user")
EXTERNAL_TIERS = ("optional", "user")
BUILTIN_DIR = ROOT / "modules"
USER_DIR = HOME / ".config/atom-plasma/modules"

# First-party desktop capabilities woven into Core. Keep IDs aligned with settings.json `features.*`
# for seamless backwards compatibility.
NATIVE_MODULES = [
    {
        "id": "tiling",
        "name": "Tiling",
        "subtitle": "Per-screen auto-tiling (Krohnkite), its bar toggle and Meta+Alt+T",
        "icon": "grid_view",
        "bar_slot": "status",
        "order": 10,
        "plasmoid": "com.viviatech.tiling",
        "capabilities": ["krohnkite"],
    },
    {
        "id": "islands",
        "name": "Bar islands",
        "subtitle": "The bar's glass islands (Panel Colorizer)",
        "icon": "view_week",
        "order": 20,
        "capabilities": ["colorizer"],
    },
    {
        "id": "keyboard_lights",
        "name": "Keyboard lights",
        "subtitle": "Keyboard RGB in the screen's accents (ASUS laptops through asusd, Razer keyboards)",
        "icon": "keyboard",
        "order": 30,
        "capabilities": [],
        "capabilities_any": ["asus_keyboard", "razer"],
        "capability_missing": "an ASUS or Razer keyboard",
        "systemd": ["atom-plasma-rgb-watch.service"],
        "systemd_inactive": ["atom-plasma-rgb.service"],
    },
    {
        "id": "battery_saver",
        "name": "Battery saver",
        "subtitle": "The battery saver card on the launcher and Control Center (laptops)",
        "icon": "battery_saver",
        "order": 40,
        "capabilities": ["battery"],
        "ui": {"settings_page": "battery"},
    },
    {
        "id": "boot_theme",
        "name": "Boot theme",
        "subtitle": "Boot menu and splash theming (Limine + Plymouth)",
        "icon": "restart_alt",
        "order": 50,
        "capabilities": ["limine", "plymouth"],
    },
    {
        "id": "login_theme",
        "name": "Login theme",
        "subtitle": "The login screen follows the theme (Plasma Login Manager)",
        "icon": "login",
        "order": 60,
        "capabilities": ["plasma_login"],
    },
    {
        "id": "gamekeeper",
        "name": "Game Keeper",
        "subtitle": "Games and the couch: a controller drives the desktop, and Steam games stay tuned (Proton, shader caches)",
        "icon": "sports_esports",
        "order": 70,
        "capabilities_any": ["uinput", "steam"],
        "capability_missing": "a game controller (/dev/uinput + evdev) or Steam",
        "systemd": ["atom-plasma-pad.service", "atom-plasma-gamekeeper.timer", "atom-plasma-gamekeeper-steam.path"],
        "systemd_inactive": ["atom-plasma-gamekeeper.service", "atom-plasma-gamekeeper-pending.service"],
        "unit_needs": {"atom-plasma-pad.service": ["uinput"],
                       "atom-plasma-gamekeeper.timer": ["steam"],
                       "atom-plasma-gamekeeper-steam.path": ["steam"]},
        "ui": {"settings_page": "pad"},
    },
    {
        "id": "tv_focus",
        "name": "TV Focus",
        "subtitle": "Single-TV display switch with EDID layout and window snapshot/restore",
        "icon": "tv",
        "order": 80,
        "default_enabled": True,
    },
    {
        "id": "room",
        "name": "Room",
        "subtitle": "Smart room lighting connector and UI shell (local drivers in ~/.config/atom-plasma/room.json)",
        "icon": "light",
        "order": 90,
        "capabilities": ["room_drivers"],
        "capability_missing": "local drivers in ~/.config/atom-plasma/room.json",
        "ui": {"panel_kind": "room", "control_section": "room"},
    },
]


# ids a module had before (settings.json may still name them): new id -> old ids
FORMER_IDS = {"gamekeeper": ("gamepad",)}


def _alias_keys(mod_id):
    s = str(mod_id or "").strip().lower()
    if not s:
        return ()
    out = [s]
    for alt in (s.replace("-", "_"), s.replace("_", "-")):
        if alt not in out:
            out.append(alt)
    for new, old in FORMER_IDS.items():
        if s == new:
            out.extend(o for o in old if o not in out)
        elif s in old and new not in out:
            out.append(new)
    return tuple(out)


def _normalize_schema(raw_config):
    schema = []
    for opt in raw_config or []:
        if not isinstance(opt, dict) or not opt.get("key"):
            continue
        entry = {
            "key": str(opt["key"]),
            "label": str(opt.get("label") or opt["key"]),
            "type": str(opt.get("type") or "bool"),
            "default": opt.get("default"),
            "desc": str(opt.get("desc") or ""),
        }
        if entry["type"] == "choice":
            entry["options"] = [
                {"value": str(o["value"]), "label": str(o.get("label") or o["value"]),
                 "dots": list(o.get("dots") or [])}
                for o in (opt.get("options") or []) if isinstance(o, dict) and "value" in o
            ]
        elif entry["type"] in ("int", "number"):
            entry["min"] = opt.get("min", 0)
            entry["max"] = opt.get("max", 100)
            entry["step"] = opt.get("step", 1)
        schema.append(entry)
    return schema


def _normalize_entry(raw, tier, builtin, mdir):
    mid = str(raw.get("id") or mdir.name).strip().lower()
    if not mid or not all(c.isalnum() or c in "-_" for c in mid):
        return None
    plasmoid = str(raw.get("plasmoid") or "").strip()
    plasmoid_path = None
    if plasmoid:
        for cand in (mdir / "plasmoid", mdir / plasmoid, ROOT / "plasmoids" / plasmoid):
            if (cand / "metadata.json").is_file():
                plasmoid_path = cand
                break
    systemd_units = [str(u) for u in (raw.get("systemd") or []) if isinstance(u, str) and u.strip()]
    systemd_inactive = [str(u) for u in (raw.get("systemd_inactive") or []) if isinstance(u, str) and u.strip()]
    systemd_paths = []
    qml_paths = []
    if tier != "native":
        if (mdir / "systemd").is_dir():
            systemd_paths = sorted(f for f in (mdir / "systemd").iterdir() if f.suffix in (".service", ".timer"))
        qml_dir = mdir / "qml"
        if qml_dir.is_dir():
            qml_paths = sorted(d for d in qml_dir.iterdir() if d.is_dir() and (d / "qmldir").is_file())
    setup = str(raw.get("setup") or "").strip()
    raw_lc = raw.get("lifecycle")
    if isinstance(raw_lc, list):
        lifecycle = [str(x).strip().lower() for x in raw_lc if isinstance(x, str) and x.strip()]
    elif setup:
        lifecycle = ["enable", "disable"]
    else:
        lifecycle = []
    ui_raw = raw.get("ui")
    ui = {str(k): v for k, v in ui_raw.items()} if isinstance(ui_raw, dict) else {}
    return {
        "id": mid,
        "tier": tier,
        "name": str(raw.get("name") or mid.replace("_", " ").replace("-", " ").title()),
        "subtitle": str(raw.get("subtitle") or ""),
        "icon": str(raw.get("icon") or "extension"),
        "accent": str(raw.get("accent") or ""),
        "bar_slot": str(raw.get("bar_slot") or ""),
        "order": int(raw.get("order", 100)),
        "plasmoid": plasmoid,
        "portal_kind": str(raw.get("portal_kind") or ""),
        "desk": bool(raw.get("desk", False)),
        "desk_flag": str(raw.get("desk_flag") or ""),
        "desk_opt": str(raw.get("desk_opt") or ""),
        "capabilities": [str(c) for c in (raw.get("capabilities") or []) if isinstance(c, str)],
        "capabilities_any": [str(c) for c in (raw.get("capabilities_any") or []) if isinstance(c, str)],
        "capability_missing": str(raw.get("capability_missing") or ""),
        "default_enabled": raw.get("default_enabled") if isinstance(raw.get("default_enabled"), bool) else None,
        "systemd": systemd_units,
        "systemd_inactive": systemd_inactive,
        "unit_needs": {str(u): [str(c) for c in (n or []) if isinstance(c, str)]
                       for u, n in (raw.get("unit_needs") or {}).items() if isinstance(n, list)},
        "setup": setup,
        "lifecycle": lifecycle,
        "ui": ui,
        "schema": _normalize_schema(raw.get("config")),
        "builtin": builtin,
        "dir": str(mdir),
        "plasmoid_path": str(plasmoid_path) if plasmoid_path else "",
        "systemd_paths": [str(p) for p in systemd_paths],
        "qml_paths": [str(p) for p in qml_paths],
    }


def _load_manifest(path, builtin):
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    raw_tier = str(raw.get("tier") or "").strip().lower()
    if builtin:
        tier = raw_tier if raw_tier in ("native", "optional") else "optional"
    else:
        tier = "user"
    return _normalize_entry(raw, tier=tier, builtin=builtin, mdir=path.parent)


def _want_tiers(tiers):
    if tiers is None:
        return set(TIERS)
    if isinstance(tiers, str):
        return {tiers}
    return set(tiers)


def discover(tiers=None):
    """All discovered modules across requested tiers (`native`, `optional`, `user`), ordered cleanly."""
    want = _want_tiers(tiers)
    by_id = {}
    if "native" in want:
        for raw in NATIVE_MODULES:
            mod = _normalize_entry(raw, tier="native", builtin=True, mdir=ROOT)
            if mod:
                by_id[mod["id"]] = mod
    for root, builtin, default_tier in ((BUILTIN_DIR, True, "optional"), (USER_DIR, False, "user")):
        if default_tier not in want and not (builtin and "native" in want):
            continue
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            mf = child / "module.json"
            if child.is_dir() and mf.is_file():
                mod = _load_manifest(mf, builtin)
                if mod and mod["tier"] in want:
                    by_id[mod["id"]] = mod
    return sorted(by_id.values(), key=lambda m: (0 if m["tier"] == "native" else 1, m["order"], m["id"]))


def get(mod_id, tiers=None):
    """Find a module by canonical ID or hyphen/underscore alias."""
    aliases = _alias_keys(mod_id)
    if not aliases:
        return None
    mods = discover(tiers=tiers)
    for key in aliases:
        for m in mods:
            if m["id"] == key:
                return m
    return None


def detected(mod):
    """Whether this machine appears to have what `mod` needs."""
    needs = mod.get("capabilities") or []
    any_of = mod.get("capabilities_any") or []
    if not needs and not any_of:
        return True
    f = caps.found()
    if not all(f.get(c, False) for c in needs):
        return False
    if any_of and not any(f.get(c, False) for c in any_of):
        return False
    return True


CAP_LABELS = {
    "krohnkite": "Krohnkite",
    "colorizer": "Panel Colorizer",
    "asus_keyboard": "ASUS keyboard",
    "razer": "Razer keyboard",
    "battery": "Battery",
    "limine": "Limine",
    "plymouth": "Plymouth",
    "plasma_login": "Plasma Login Manager",
    "uinput": "/dev/uinput + evdev",
    "steam": "Steam",
    "room_drivers": "Local drivers (room.json)",
    "arch": "Arch/CachyOS",
}


def missing_capabilities(mod):
    """List of missing capability names (or human hint for `capabilities_any`) for `mod`."""
    f = caps.found()
    missing = [c for c in (mod.get("capabilities") or []) if not f.get(c, False)]
    any_of = mod.get("capabilities_any") or []
    if any_of and not any(f.get(c, False) for c in any_of):
        missing.append(mod.get("capability_missing") or " or ".join(any_of))
    return missing


def found_text(mod):
    """Short human-readable hardware/dependency probe status for UI surfaces (AtomSettings, CLI)."""
    needs = mod.get("capabilities") or []
    any_of = mod.get("capabilities_any") or []
    if not needs and not any_of:
        return "Available"
    f = caps.found()
    if detected(mod):
        present = [CAP_LABELS.get(c, c) for c in needs if f.get(c, False)]
        present += [CAP_LABELS.get(c, c) for c in any_of if f.get(c, False)]
        return " · ".join(present) if present else "Available"
    miss = missing_capabilities(mod)
    if len(miss) == 1 and miss[0] == "battery":
        return "No battery on this machine"
    if len(miss) == 1 and miss[0] in ("krohnkite", "colorizer", "plasma_login"):
        return f"{CAP_LABELS[miss[0]]} not found"
    pretty = [CAP_LABELS.get(c, c) for c in miss]
    return "Needs " + " + ".join(pretty)


def _normalize_mode(val):
    if isinstance(val, bool):
        return "on" if val else "off"
    s = str(val or "").strip().lower()
    if s in ("on", "true", "1"):
        return "on"
    if s in ("off", "false", "0"):
        return "off"
    if s == "auto":
        return "auto"
    return None


def mode(mod_id, cfg=None):
    """Configured mode for `mod_id`: `'auto' | 'on' | 'off'` (`modules.<id>` overrides `features.<id>`)."""
    cfg = util.settings() if cfg is None else cfg
    aliases = _alias_keys(mod_id)
    mods_cfg = cfg.get("modules") or {}
    for k in aliases:
        entry = mods_cfg.get(k)
        if isinstance(entry, dict):
            m = _normalize_mode(entry.get("mode"))
            if m is not None:
                return m
            if isinstance(entry.get("enabled"), bool):
                return "on" if entry["enabled"] else "off"
    feats_cfg = cfg.get("features") or {}
    for k in aliases:
        if k in feats_cfg:
            m = _normalize_mode(feats_cfg.get(k))
            if m is not None:
                return m
    return "auto"


def is_enabled(mod_id, cfg=None):
    """Whether module `mod_id` is effectively enabled."""
    cfg = util.settings() if cfg is None else cfg
    mod = get(mod_id)
    cid = mod["id"] if mod else str(mod_id)
    m = mode(cid, cfg)
    if m == "on":
        return True
    if m == "off":
        return False
    if not mod:
        return False
    if isinstance(mod.get("default_enabled"), bool):
        return mod["default_enabled"]
    return detected(mod)


def module_config(mod_id, cfg=None):
    """Resolved per-module config dict (manifest defaults overlaid by settings.json modules.<id>.config)."""
    cfg = util.settings() if cfg is None else cfg
    mod = get(mod_id)
    cid = mod["id"] if mod else str(mod_id)
    out = {opt["key"]: opt["default"] for opt in (mod["schema"] if mod else [])}
    mods_cfg = cfg.get("modules") or {}
    for k in _alias_keys(cid):
        stored = (mods_cfg.get(k) or {}).get("config")
        if isinstance(stored, dict):
            for ck, cv in stored.items():
                out[ck] = cv
            break
    return out


def bar_modules(slot="meters", cfg=None):
    """Enabled modules placed in `slot`, in display order."""
    cfg = util.settings() if cfg is None else cfg
    return [m for m in discover() if m["bar_slot"] == slot and m["plasmoid"] and is_enabled(m["id"], cfg)]


def all_bar_plasmoids(slot="meters"):
    """Every discovered module plasmoid targeting `slot`, in display order (enabled or not)."""
    return [m["plasmoid"] for m in discover() if m["bar_slot"] == slot and m["plasmoid"]]


def desk_flags(cfg=None):
    """Map of `{desk_flag: bool}` for every module participating in the desktop layer (`_desk`)."""
    cfg = util.settings() if cfg is None else cfg
    out = {}
    for m in discover():
        if not m["desk"]:
            continue
        flag = m["desk_flag"] or m["id"]
        on = is_enabled(m["id"], cfg)
        if on and m["desk_opt"]:
            on = bool(module_config(m["id"], cfg).get(m["desk_opt"], True))
        out[flag] = on
    return out


def desk_overlays(cfg=None):
    """List of `{"id": mod_id, "qml": abs_path}` for every enabled module declaring `ui.desk_clock_qml`."""
    cfg = util.settings() if cfg is None else cfg
    out = []
    for m in discover():
        rel = (m.get("ui") or {}).get("desk_clock_qml")
        if not rel or not is_enabled(m["id"], cfg):
            continue
        if m["desk_opt"] and not bool(module_config(m["id"], cfg).get(m["desk_opt"], True)):
            continue
        qml_path = (Path(m["dir"]) / rel).resolve()
        if qml_path.is_file():
            out.append({"id": m["id"], "qml": str(qml_path)})
    return out


def top_overlays():
    """List of `{"id", "qml", "default"}` for every module declaring `ui.top_qml`: a component the top strip
    (com.viviatech.glimpse's band, one per screen) lays over its bezel while that module is on (it reads the
    module's live mode through Atom.Prefs, so turning a module on or off needs no palette rewrite; `default` = its
    default_enabled)."""
    out = []
    for m in discover():
        rel = (m.get("ui") or {}).get("top_qml")
        if not rel:
            continue
        qml_path = (Path(m["dir"]) / rel).resolve()
        if qml_path.is_file():
            on = m["default_enabled"] if isinstance(m.get("default_enabled"), bool) else detected(m)
            out.append({"id": m["id"], "qml": str(qml_path), "default": on})
    return out


def control_tiles():
    """List of `{"id", "label", "icon", "offIcon", "onSub", "offSub", "default"}` for every module declaring
    `ui.control_tile`: a quick toggle in the Control Center that switches the whole module on or off (its units
    start and stop with it, so turning one off frees what it holds). The tile reads the live mode through
    Atom.Prefs, so it is listed whether the module is on or off; `default` = its default_enabled."""
    out = []
    for m in discover():
        t = (m.get("ui") or {}).get("control_tile")
        if not isinstance(t, dict):
            continue
        on = m["default_enabled"] if isinstance(m.get("default_enabled"), bool) else detected(m)
        icon = str(t.get("icon") or m.get("icon") or "extension")
        out.append({"id": m["id"], "label": str(t.get("label") or m["name"]), "icon": icon,
                    "offIcon": str(t.get("off_icon") or icon), "onSub": str(t.get("on_sub") or "On"),
                    "offSub": str(t.get("off_sub") or "Off"), "default": on})
    return out


def unit_wanted(mod, unit):
    """Whether this machine has what one of `mod`'s units needs (manifest `unit_needs`)."""
    f = caps.found()
    return all(f.get(c, False) for c in (mod.get("unit_needs") or {}).get(unit, ()))


def module_units(cfg=None):
    """Systemd user units belonging to enabled modules (deduplicated, preserving order; a unit whose
    needs this machine lacks is left out)."""
    cfg = util.settings() if cfg is None else cfg
    out = []
    for m in discover():
        if is_enabled(m["id"], cfg):
            for u in m["systemd"]:
                if u not in out and unit_wanted(m, u):
                    out.append(u)
    return out


def all_module_units():
    """Map of `{unit_name: module_id}` for all units declared by any module."""
    out = {}
    for m in discover():
        for u in m["systemd"] + m["systemd_inactive"]:
            out[u] = m["id"]
    return out


def inactive_units():
    """Set of module-owned unit names that are triggered on demand (timer/udev) rather than kept active."""
    out = set()
    for m in discover():
        out.update(m["systemd_inactive"])
    return out


def state_list(cfg=None, tiers=None):
    """JSON-serializable list of modules with live enabled/mode/detected state and resolved config."""
    cfg = util.settings() if cfg is None else cfg
    out = []
    for m in discover(tiers=tiers):
        out.append({
            "id": m["id"],
            "tier": m["tier"],
            "name": m["name"],
            "subtitle": m["subtitle"],
            "icon": m["icon"],
            "accent": m["accent"],
            "barSlot": m["bar_slot"],
            "order": m["order"],
            "plasmoid": m["plasmoid"],
            "portalKind": m["portal_kind"],
            "desk": m["desk"],
            "ui": m["ui"],
            "builtin": m["builtin"],
            "dir": m["dir"],
            "detected": detected(m),
            "foundText": found_text(m),
            "missing": missing_capabilities(m),
            "mode": mode(m["id"], cfg),
            "enabled": is_enabled(m["id"], cfg),
            "config": module_config(m["id"], cfg),
            "schema": m["schema"],
        })
    return out


def _coerce_value(opt, raw):
    kind = opt["type"]
    if kind == "bool":
        if isinstance(raw, bool):
            return raw
        s = str(raw).strip().lower()
        if s in ("true", "1", "on", "yes"):
            return True
        if s in ("false", "0", "off", "no"):
            return False
        raise ValueError(f"{opt['key']} takes true or false")
    if kind == "choice":
        allowed = [o["value"] for o in opt.get("options") or []]
        v = str(raw).strip()
        if allowed and v not in allowed:
            raise ValueError(f"{opt['key']} must be one of: {', '.join(allowed)}")
        return v
    if kind == "int":
        v = int(float(raw))
        return max(int(opt.get("min", v)), min(int(opt.get("max", v)), v))
    if kind == "number":
        v = float(raw)
        return max(float(opt.get("min", v)), min(float(opt.get("max", v)), v))
    return str(raw)


def _run_setup(mod, *args, timeout=20):
    if not mod.get("setup"):
        return None
    script = Path(mod["dir"]) / mod["setup"]
    if not script.is_file():
        return None
    cmd = (sys.executable, str(script), *args) if script.suffix == ".py" else (str(script), *args)
    return util.run(*cmd, quiet=True, timeout=timeout)


def _parse_json_stdout(res):
    if res is None or res.returncode != 0:
        return None
    text = (res.stdout or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _sync_units(mod, on):
    # `systemctl disable` on a linked unit removes the link itself, so switching a module back on links
    # its unit files again (as `rice.py install` does), else the enable below would find nothing
    units_dir = HOME / ".config/systemd/user"
    if on:
        relinked = False
        for src in mod.get("systemd_paths") or ():
            dst = units_dir / Path(src).name
            if not dst.exists() and not dst.is_symlink():
                units_dir.mkdir(parents=True, exist_ok=True)
                dst.symlink_to(src)
                relinked = True
        if relinked:
            util.run("systemctl", "--user", "daemon-reload", quiet=True, timeout=15)
    for u in mod["systemd"]:
        unit_file = units_dir / u
        if not unit_file.exists():
            continue
        want = on and unit_wanted(mod, u)
        util.run("systemctl", "--user", "enable" if want else "disable", "--now", u, quiet=True, timeout=15)


def _sync_hooks(mod, on, cfg):
    action = "enable" if on else "disable"
    if mod.get("setup") and action in mod.get("lifecycle", ()):
        _run_setup(mod, action)


def run_install_hooks(plan, cfg=None):
    """Run declared `install` lifecycle hooks for every enabled module.
    Returns `(notes: list[str], rewritten: set[Path])`."""
    cfg = util.settings() if cfg is None else cfg
    notes = []
    rewritten = set()
    for m in discover():
        if not is_enabled(m["id"], cfg) or not m["setup"] or "install" not in m["lifecycle"]:
            continue
        res = _run_setup(m, "install", *(["--dry"] if plan.dry else []))
        data = _parse_json_stdout(res)
        if not isinstance(data, dict):
            continue
        plan.done += [str(x) for x in (data.get("done") or [])]
        plan.blocked += [str(x) for x in (data.get("blocked") or [])]
        notes += [str(x) for x in (data.get("notes") or [])]
        for p in data.get("rewritten") or []:
            if isinstance(p, str) and p:
                rewritten.add(Path(p))
    return notes, rewritten


def doctor_checks(cfg=None):
    """Run declared `doctor` lifecycle hooks for every enabled module.
    Returns `[(ok: bool, what: str, fix: str)]`."""
    cfg = util.settings() if cfg is None else cfg
    out = []
    for m in discover():
        if not is_enabled(m["id"], cfg) or not m["setup"] or "doctor" not in m["lifecycle"]:
            continue
        res = _run_setup(m, "doctor")
        data = _parse_json_stdout(res)
        if not isinstance(data, list):
            continue
        for item in data:
            if isinstance(item, dict) and "ok" in item and "what" in item:
                out.append((bool(item["ok"]), str(item["what"]), str(item.get("fix") or "")))
    return out


def _refresh_desk(cfg):
    try:
        from . import screens
        p = util.load_json(util.STATE / "palette.json")
        ss = screens.screens(cfg)
        if p and ss:
            screens.apply_screens(ss, cfg, p)
    except Exception as e:
        util.warn("modules: desk refresh skipped: %s", e)


def _ensure_bar_widget(mod, cfg):
    qml_dest = HOME / ".local/lib/qt6/qml"
    for qp_str in mod.get("qml_paths") or ():
        qp = Path(qp_str)
        link = qml_dest / qp.name
        if not link.exists():
            try:
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(qp)
            except OSError:
                pass
    if not mod["plasmoid"] or mod["bar_slot"] != "meters":
        return
    if mod["plasmoid_path"]:
        link = HOME / ".local/share/plasma/plasmoids" / mod["plasmoid"]
        if not link.exists():
            try:
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(Path(mod["plasmoid_path"]))
            except OSError:
                pass
    try:
        from . import panel
        panel.sync_meter_modules(cfg)
    except Exception as e:
        util.warn("modules: bar sync skipped: %s", e)


def set_mode(mod_id, raw_mode, apply_live=True):
    """Set `mod_id` to `'auto' | 'on' | 'off'`, persist settings, and sync units/hooks/desk/bar.
    Returns effective enabled bool."""
    mod = get(mod_id)
    if not mod:
        raise SystemExit(f"unknown module {mod_id!r}")
    norm = _normalize_mode(raw_mode)
    if norm is None:
        raise SystemExit(f"mode must be auto, on or off (got {raw_mode!r})")
    cid = mod["id"]
    util.hold_lock()
    cfg = util.user_settings()
    entry = cfg.setdefault("modules", {}).setdefault(cid, {})
    entry["mode"] = norm
    if norm == "auto":
        entry.pop("enabled", None)
    else:
        entry["enabled"] = (norm == "on")
    if mod["tier"] == "native" or cid in (cfg.get("features") or {}):
        cfg.setdefault("features", {})[cid] = norm
    util.save_settings(cfg)
    full = util.settings()
    on = is_enabled(cid, full)
    if apply_live:
        _sync_units(mod, on)
        _sync_hooks(mod, on, full)
        if mod["desk"]:
            _refresh_desk(full)
        if on:
            _ensure_bar_widget(mod, full)
    return on


def set_enabled(mod_id, on, apply_live=True):
    """Enable or disable `mod_id`, persist settings, and sync hooks/systemd/desk/bar."""
    return set_mode(mod_id, "on" if on else "off", apply_live=apply_live)


def set_option(mod_id, key, raw_value, apply_live=True):
    """Set a single config option on `mod_id`, validated against its manifest schema."""
    mod = get(mod_id)
    if not mod:
        raise SystemExit(f"unknown module {mod_id!r}")
    opt = next((o for o in mod["schema"] if o["key"] == key), None)
    if not opt:
        raise SystemExit(f"module {mod['id']!r} has no option {key!r}")
    try:
        val = _coerce_value(opt, raw_value)
    except (ValueError, TypeError) as e:
        raise SystemExit(str(e))
    cid = mod["id"]
    util.hold_lock()
    cfg = util.user_settings()
    entry = cfg.setdefault("modules", {}).setdefault(cid, {})
    entry.setdefault("config", {})[key] = val
    util.save_settings(cfg)
    if apply_live and mod["desk"]:
        _refresh_desk(util.settings())
    return val


def main(args):
    sub = args[0] if args else "list"
    if sub == "list":
        tiers = None
        if len(args) >= 3 and args[1] == "--tier":
            t = args[2].strip().lower()
            tiers = None if t == "all" else tuple(x.strip() for x in t.split(",") if x.strip())
        print(json.dumps({"dir": str(USER_DIR), "modules": state_list(tiers=tiers)}))
    elif sub in ("enable", "disable", "toggle"):
        if len(args) < 2:
            raise SystemExit(f"rice.py modules {sub} <id>")
        mid = args[1]
        on = True if sub == "enable" else False if sub == "disable" else not is_enabled(mid)
        res = set_enabled(mid, on)
        print(json.dumps({"id": mid, "enabled": res, "mode": mode(mid)}))
    elif sub == "mode":
        if len(args) < 3:
            raise SystemExit("rice.py modules mode <id> auto|on|off")
        mid = args[1]
        res = set_mode(mid, args[2])
        print(json.dumps({"id": mid, "enabled": res, "mode": mode(mid)}))
    elif sub == "set":
        if len(args) < 4:
            raise SystemExit("rice.py modules set <id> <key> <value>")
        val = set_option(args[1], args[2], args[3])
        print(json.dumps({"id": args[1], "key": args[2], "value": val}))
    else:
        raise SystemExit("rice.py modules list [--tier native|optional|user|all]|enable|disable|toggle|mode|set ...")
