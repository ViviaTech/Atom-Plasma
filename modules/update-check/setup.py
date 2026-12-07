#!/usr/bin/env python3
"""Lifecycle hook for the optional `update_check` module (enable | disable | install [--dry] | doctor).

Manages only this module's reminder hook (`modules/update-check/bin/update-check.py --remind`) in
~/.claude/settings.json when Claude Code is installed, migrating legacy `bin/update-check.py` or
root `update-check.py` paths cleanly.
"""
import json
import re
import sys
from pathlib import Path

MOD_DIR = Path(__file__).resolve().parent
ROOT = MOD_DIR.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from atom import caps, util  # noqa: E402

HOME = Path.home()
SETTINGS = HOME / ".claude/settings.json"
BASE = "~/.config/plasma-rice/"
HOOK_CMD = "modules/update-check/bin/update-check.py --remind"
_OLD = re.compile(r"(plasma-rice/)(?:bin/)?(update-check\.py)\b")


def _moved(command):
    return _OLD.sub(r"\1modules/update-check/bin/\2", command)


def _matches_self(command):
    return "plasma-rice/" in command and "update-check.py" in command


def plan(text, enabled=True):
    """Plan updates to ~/.claude/settings.json for update-check's UserPromptSubmit reminder hook.
    Returns `(new_text_or_None, [descriptions])`. Raises ValueError if not a JSON object."""
    settings = json.loads(text) if text.strip() else {}
    if not isinstance(settings, dict):
        raise ValueError("not a JSON object")
    done = []
    hooks = settings.get("hooks") if isinstance(settings.get("hooks"), dict) else {}
    ups = hooks.get("UserPromptSubmit") if isinstance(hooks.get("UserPromptSubmit"), list) else []

    if enabled:
        has_hook = False
        for g in ups:
            for h in g.get("hooks", []):
                cmd = h.get("command")
                if isinstance(cmd, str) and _matches_self(cmd):
                    new_cmd = _moved(cmd)
                    if new_cmd != cmd:
                        done.append(f"moved update-check hook: {cmd}")
                        h["command"] = new_cmd
                    if ("plasma-rice/" + HOOK_CMD) in h["command"]:
                        has_hook = True
        if not has_hook:
            hook = {"type": "command", "command": BASE + HOOK_CMD, "timeout": 5}
            settings.setdefault("hooks", {}).setdefault("UserPromptSubmit", []).append({"hooks": [hook]})
            done.append(f"hook UserPromptSubmit: {HOOK_CMD}")
    else:
        kept_groups = []
        removed = False
        for g in ups:
            gh = g.get("hooks", [])
            kept = [h for h in gh if not (isinstance(h.get("command"), str) and _matches_self(h["command"]))]
            if len(kept) != len(gh):
                removed = True
            if kept:
                g = dict(g, hooks=kept)
                kept_groups.append(g)
        if removed:
            if kept_groups:
                settings["hooks"]["UserPromptSubmit"] = kept_groups
            elif "UserPromptSubmit" in hooks:
                del settings["hooks"]["UserPromptSubmit"]
            done.append(f"removed hook UserPromptSubmit: {HOOK_CMD}")

    if not done:
        return None, []
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n", done


def _apply(enabled=True, dry=False):
    if enabled and not caps.found().get("claude") and not SETTINGS.exists():
        return {"done": [], "blocked": [], "notes": [], "rewritten": []}
    if not enabled and not SETTINGS.exists():
        return {"done": [], "blocked": [], "notes": [], "rewritten": []}
    path = SETTINGS.resolve()
    try:
        new, what = plan(path.read_text() if path.exists() else "", enabled=enabled)
    except (OSError, ValueError):
        return {"done": [], "blocked": [f"{SETTINGS} isn't a JSON object: update-check hook wasn't updated"],
                "notes": [], "rewritten": [str(SETTINGS)]}
    done = [f"Update Check: {w}" for w in what]
    if new and not dry:
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
        util.write_if_changed(path, new)
        path.chmod(mode)
    return {"done": done, "blocked": [], "notes": [], "rewritten": [str(SETTINGS)]}


def _doctor():
    if not caps.found().get("claude"):
        return []
    try:
        _, todo = plan(SETTINGS.read_text() if SETTINGS.exists() else "", enabled=True)
    except (OSError, ValueError):
        todo = ["~/.claude/settings.json can't be read as JSON"]
    return [{
        "ok": not todo,
        "what": "Update check reminder hook in ~/.claude/settings.json" + (f": {'; '.join(todo)}" if todo else ""),
        "fix": "rice.py install",
    }]


def main(argv):
    cmd = argv[0] if argv else "enable"
    dry = "--dry" in argv[1:]
    if cmd == "enable":
        print(json.dumps(_apply(enabled=True, dry=False)))
    elif cmd == "disable":
        print(json.dumps(_apply(enabled=False, dry=False)))
    elif cmd == "install":
        print(json.dumps(_apply(enabled=True, dry=dry)))
    elif cmd == "doctor":
        print(json.dumps(_doctor()))
    else:
        raise SystemExit(f"usage: {Path(__file__).name} enable|disable|install [--dry]|doctor")


if __name__ == "__main__":
    main(sys.argv[1:])
