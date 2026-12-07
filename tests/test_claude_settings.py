"""Claude & Update-Check lifecycle hooks: what `modules/claude/claude_hooks.py` and
`modules/update-check/setup.py` do to Claude Code's ~/.claude/settings.json. Adds missing hooks,
migrates legacy root or bin/ paths to modules/<id>/bin/, preserves user hooks and custom status
lines, and is idempotent."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


claude = _load("claude_hooks", "modules/claude/claude_hooks.py")
uc_setup = _load("update_check_setup", "modules/update-check/setup.py")


def commands(settings, event):
    return [h["command"] for g in settings.get("hooks", {}).get(event, []) for h in g.get("hooks", [])]


class ClaudeSettings(unittest.TestCase):
    def test_fresh(self):
        text, done = claude.plan("")
        s = json.loads(text)
        for event, matcher, command, background in claude.wanted():
            self.assertIn(claude.BASE + command, commands(s, event))
        self.assertEqual(s["statusLine"]["command"], claude.BASE + "modules/claude/bin/claude-statusline.sh")
        pre = s["hooks"]["PreToolUse"][0]
        self.assertEqual(pre["matcher"], "*")
        self.assertTrue(pre["hooks"][0]["async"])
        self.assertEqual(claude.plan(text), (None, []))              # once is enough
        # Decoupled: claude module does not manage update-check's hook
        self.assertFalse(any("update-check" in c for c in commands(s, "UserPromptSubmit")))

    def test_old_paths_move_and_the_rest_stays(self):
        old = {
            "model": "opus",
            "hooks": {
                "PreToolUse": [{"matcher": "*", "hooks": [
                    {"type": "command", "command": "~/.config/plasma-rice/clawd-hook.sh pre", "timeout": 5, "async": True},
                    {"type": "command", "command": "my-own-hook.sh"}]}],
                "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "$HOME/.config/plasma-rice/bin/ask.sh --remind"}]}],
            },
            "statusLine": {"type": "command", "command": "~/.claude/statusline.sh", "padding": 0},
        }
        text, done = claude.plan(json.dumps(old, indent=2))
        s = json.loads(text)
        self.assertEqual(s["model"], "opus")
        self.assertEqual(commands(s, "PreToolUse"), ["~/.config/plasma-rice/modules/claude/bin/clawd-hook.sh pre", "my-own-hook.sh"])
        self.assertIn("$HOME/.config/plasma-rice/modules/claude/bin/ask.sh --remind", commands(s, "UserPromptSubmit"))
        self.assertEqual(sum("ask.sh" in c for c in commands(s, "UserPromptSubmit")), 1)   # moved, not added again
        self.assertEqual(s["statusLine"]["command"], "~/.claude/statusline.sh")            # yours stays
        self.assertTrue(any("modules/claude/bin/" in d for d in done))

    def test_not_an_object(self):
        with self.assertRaises(ValueError):
            claude.plan("[1, 2]")
        with self.assertRaises(ValueError):
            claude.plan("{broken")


class UpdateCheckHooks(unittest.TestCase):
    def test_install_migrate_and_disable(self):
        # Fresh add
        text, done = uc_setup.plan("", enabled=True)
        self.assertTrue(done)
        s = json.loads(text)
        self.assertIn("~/.config/plasma-rice/modules/update-check/bin/update-check.py --remind",
                      commands(s, "UserPromptSubmit"))
        self.assertEqual(uc_setup.plan(text, enabled=True), (None, []))

        # Migrate from legacy bin/update-check.py
        legacy = {
            "hooks": {
                "UserPromptSubmit": [
                    {"hooks": [{"type": "command", "command": "~/.config/plasma-rice/bin/update-check.py --remind", "timeout": 5}]},
                    {"hooks": [{"type": "command", "command": "user-hook.sh"}]},
                ]
            }
        }
        migrated, mdone = uc_setup.plan(json.dumps(legacy), enabled=True)
        self.assertTrue(mdone)
        ms = json.loads(migrated)
        self.assertEqual(commands(ms, "UserPromptSubmit"),
                         ["~/.config/plasma-rice/modules/update-check/bin/update-check.py --remind", "user-hook.sh"])

        # Disable removes only update-check hook and keeps user hook
        disabled, ddone = uc_setup.plan(migrated, enabled=False)
        self.assertTrue(ddone)
        ds = json.loads(disabled)
        self.assertEqual(commands(ds, "UserPromptSubmit"), ["user-hook.sh"])


if __name__ == "__main__":
    unittest.main()
