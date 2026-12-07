#!/usr/bin/env python3
"""Lifecycle hook for the optional `claude` module (enable | disable | install [--dry] | doctor)."""
import json
import sys
from pathlib import Path

MOD_DIR = Path(__file__).resolve().parent
ROOT = MOD_DIR.parent.parent
for p in (str(MOD_DIR), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import claude_hooks  # noqa: E402
from atom import util  # noqa: E402


def _apply(dry=False):
    path = claude_hooks.SETTINGS.resolve()
    done, blocked, notes = [], [], []
    try:
        new, what = claude_hooks.plan(path.read_text() if path.exists() else "")
    except (OSError, ValueError):
        blocked.append(f"{claude_hooks.SETTINGS} isn't a JSON object: Clawd's hooks weren't added")
        return {"done": done, "blocked": blocked, "notes": notes, "rewritten": [str(claude_hooks.SETTINGS)]}
    if new:
        done = [f"Claude Code: {w}" for w in what]
        if not dry:
            mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
            util.write_if_changed(path, new)
            path.chmod(mode)
        notes.append("Claude Code reads its hooks when a session starts: restart open sessions (or review them in /hooks)")
    return {"done": done, "blocked": blocked, "notes": notes, "rewritten": [str(claude_hooks.SETTINGS)]}


def _doctor():
    todo = claude_hooks.missing()
    return [{
        "ok": not todo,
        "what": "Claude Code tells Clawd what it's doing (hooks in ~/.claude/settings.json)"
                + (f": {'; '.join(todo)}" if todo else ""),
        "fix": "rice.py install, then restart Claude Code",
    }]


def main(argv):
    cmd = argv[0] if argv else "enable"
    dry = "--dry" in argv[1:]
    if cmd == "enable":
        print(json.dumps(_apply(dry=False)))
    elif cmd == "disable":
        print(json.dumps({"done": [], "blocked": [], "notes": []}))
    elif cmd == "install":
        print(json.dumps(_apply(dry=dry)))
    elif cmd == "doctor":
        print(json.dumps(_doctor()))
    else:
        raise SystemExit(f"usage: {Path(__file__).name} enable|disable|install [--dry]|doctor")


if __name__ == "__main__":
    main(sys.argv[1:])
