"""Selector styles: how the focus's highlight moves (Rice Selector, qml/Rice/Selector.qml) on the launcher's pages
(Theme page, Atom Manager, Games) and in Atom Settings.

A style is a folder with a Motion.qml (the contract: qml/Rice/selectors/README.md) and a selector.json
({"name": ..., "description": ...}). Built in under qml/Rice/selectors/<id>/ (fade, the default; glide), your own
under ~/.config/atom-plasma/selectors/<id>/ (a built-in id always means the built-in one). settings selector.style
picks one (`rice.py selector NAME`); Prefs.selectorStyle reads it live, so nothing restarts."""
import json
import re

from . import util
from .util import HOME, ROOT

BUILTIN_DIR = ROOT / "qml/Rice/selectors"
USER_DIR = HOME / ".config/atom-plasma/selectors"
DEFAULT = "fade"
ORDER = ("fade", "glide")           # the built-in ones first, in this order; then yours by name
ID = re.compile(r"^[a-z0-9-]+$")


def _style(d, builtin):
    if not ID.match(d.name) or not (d / "Motion.qml").is_file():
        return None
    meta = util.load_json(d / "selector.json", {}) or {}
    if not isinstance(meta, dict):
        meta = {}
    return {"id": d.name, "name": str(meta.get("name") or d.name.replace("-", " ").capitalize()),
            "description": str(meta.get("description") or ""), "builtin": builtin, "path": str(d)}


def discover():
    """Every style there is: the built-in ones, then yours (a folder named like a built-in one is skipped)."""
    out = {}
    for root, builtin in ((BUILTIN_DIR, True), (USER_DIR, False)):
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            if d.is_dir() and d.name not in out and (s := _style(d, builtin)):
                out[d.name] = s
    rank = {k: i for i, k in enumerate(ORDER)}
    return sorted(out.values(), key=lambda s: (rank.get(s["id"], len(ORDER)), s["name"].lower()))


def current(cfg=None):
    """The style in use: settings selector.style when it's there, else the default (as Rice Selector falls back)."""
    cfg = cfg if cfg is not None else util.settings()
    want = str((cfg.get("selector") or {}).get("style") or DEFAULT)
    return want if any(s["id"] == want for s in discover()) else DEFAULT


def info(cfg=None):
    """For the Theme page: every style, the one in use marked, and where yours go."""
    now = current(cfg)
    return {"styles": [dict(s, current=s["id"] == now) for s in discover()], "current": now, "dir": str(USER_DIR)}


def choose(style):
    """Use this style (settings selector.style); False if there's no such style."""
    if not any(s["id"] == style for s in discover()):
        return False
    util.hold_lock()
    cfg = util.user_settings()
    cfg.setdefault("selector", {})["style"] = style
    util.save_settings(cfg)
    return True
