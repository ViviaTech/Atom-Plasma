"""Claude Code hooks and status line for the optional `claude` module.

Clawd learns what Claude Code is doing from its hooks (modules/claude/bin/clawd-hook.sh writes
~/.cache/clawd/activity.json), and the usage rings read ~/.cache/claude-usage.json, written by
Claude Code's status line (modules/claude/bin/claude-statusline.sh). Both are managed in
~/.claude/settings.json by `modules/claude/setup.py`, migrating older root or `bin/` paths
cleanly.
"""
import json
import re
from pathlib import Path

HOME = Path.home()
SETTINGS = HOME / ".claude/settings.json"
BASE = "~/.config/plasma-rice/"
MOD_BIN = "modules/claude/bin/"

# (event, matcher, command after BASE, async): Clawd's hooks + check-in reminder
HOOKS = [
    ("UserPromptSubmit", None, MOD_BIN + "clawd-hook.sh prompt", True),
    ("PreToolUse", "*", MOD_BIN + "clawd-hook.sh pre", True),
    ("PostToolUse", "*", MOD_BIN + "clawd-hook.sh post", True),
    ("Notification", None, MOD_BIN + "clawd-hook.sh notify", True),
    ("PreCompact", None, MOD_BIN + "clawd-hook.sh compact", True),
    ("Stop", None, MOD_BIN + "clawd-hook.sh stop", True),
    ("SessionEnd", None, MOD_BIN + "clawd-hook.sh end", True),
    ("UserPromptSubmit", None, MOD_BIN + "ask.sh --remind", False),
]
STATUS_LINE = {"type": "command", "command": BASE + MOD_BIN + "claude-statusline.sh", "padding": 0}

# Migrate scripts from pre-bin root or legacy bin/ into modules/claude/bin/
_OLD = re.compile(r"(plasma-rice/)(?:bin/)?(clawd-hook\.sh|clawd-intent\.py|ask\.sh|claude-statusline\.sh)\b")


def wanted():
    return list(HOOKS)


def _moved(command):
    return _OLD.sub(r"\1" + MOD_BIN + r"\2", command)


def _has(settings, event, command):
    tail = "plasma-rice/" + command
    return any(tail in h.get("command", "") for g in settings.get("hooks", {}).get(event, [])
               for h in g.get("hooks", []))


def plan(text):
    """Plan updates to Claude Code's settings.json TEXT ("" when missing):
    returns `(new_text_or_None, [descriptions])`. Raises ValueError if not a JSON object."""
    settings = json.loads(text) if text.strip() else {}
    if not isinstance(settings, dict):
        raise ValueError("not a JSON object")
    done = []
    for groups in settings.get("hooks", {}).values():
        for g in groups:
            for h in g.get("hooks", []):
                if isinstance(h.get("command"), str) and _moved(h["command"]) != h["command"]:
                    done.append(f"moved to {MOD_BIN}: {h['command']}")
                    h["command"] = _moved(h["command"])
    for event, matcher, command, background in wanted():
        if _has(settings, event, command):
            continue
        hook = {"type": "command", "command": BASE + command, "timeout": 5}
        if background:
            hook["async"] = True
        group = ({"matcher": matcher} if matcher else {}) | {"hooks": [hook]}
        settings.setdefault("hooks", {}).setdefault(event, []).append(group)
        done.append(f"hook {event}: {command}")
    line = settings.get("statusLine")
    if not line:
        settings["statusLine"] = dict(STATUS_LINE)
        done.append(f"status line: {MOD_BIN}claude-statusline.sh")
    elif isinstance(line.get("command"), str) and _moved(line["command"]) != line["command"]:
        done.append(f"moved to {MOD_BIN}: {line['command']}")
        line["command"] = _moved(line["command"])
    if not done:
        return None, []
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n", done


def missing():
    """What doctor reports: hooks that aren't there (or still call legacy paths)."""
    try:
        _, done = plan(SETTINGS.read_text() if SETTINGS.exists() else "")
    except (OSError, ValueError):
        return ["~/.claude/settings.json can't be read as JSON"]
    return done


def status_line_is_ours():
    try:
        line = json.loads(SETTINGS.read_text()).get("statusLine") or {}
    except (OSError, ValueError, AttributeError):
        return False
    return "claude-statusline.sh" in str(line.get("command", ""))
