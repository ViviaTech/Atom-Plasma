"""Tests for Misc Modules (atom/modules.py), Antigravity hooks (atom/gemini.py, bin/gemini-hook.sh),
Gemini usage alerts, and dynamic meters-island panel ordering."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from atom import caps, install, migrate, modules, panel, util  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gemini = _load("gemini_hooks", ROOT / "modules/gemini/gemini_hooks.py")
gem_alerts = _load("gemini_alerts", ROOT / "modules/gemini/plasmoid/contents/code/alerts.py")
t3_act = _load("t3_activity", ROOT / "modules/gemini/bin/t3-activity.py")


class ModuleDiscoveryAndSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.orig_user_dir = modules.USER_DIR
        self.orig_settings = util.SETTINGS
        self.orig_state = util.STATE
        modules.USER_DIR = self.tmp / "user-modules"
        util.SETTINGS = self.tmp / "settings.json"
        util.STATE = self.tmp / "state"

    def tearDown(self):
        modules.USER_DIR = self.orig_user_dir
        util.SETTINGS = self.orig_settings
        util.STATE = self.orig_state
        for f in util._locks.values():
            f.close()
        util._locks.clear()

    def test_builtin_modules_discovered(self):
        mods = {m["id"]: m for m in modules.discover()}
        # Native modules woven into Core
        for nid in ("tiling", "islands", "keyboard_lights", "battery_saver",
                    "boot_theme", "login_theme", "gamekeeper", "tv_focus", "room"):
            self.assertIn(nid, mods)
            self.assertEqual(mods[nid]["tier"], "native")
            self.assertTrue(mods[nid]["builtin"])
        # Built-in optional modules under modules/<id>/
        for oid in ("claude", "gemini", "voice", "update_check"):
            self.assertIn(oid, mods)
            self.assertEqual(mods[oid]["tier"], "optional")
            self.assertTrue(mods[oid]["builtin"])
        # Tier filtering keeps ThemeStudio Misc Modules limited to optional + user
        ext = {m["id"]: m for m in modules.discover(tiers=modules.EXTERNAL_TIERS)}
        self.assertIn("claude", ext)
        self.assertNotIn("tiling", ext)
        self.assertNotIn("room", ext)
        # Hyphen/underscore alias lookup
        self.assertEqual(modules.get("tv-focus")["id"], "tv_focus")
        self.assertEqual(modules.get("battery-saver")["id"], "battery_saver")
        self.assertEqual(modules.get("update-check")["id"], "update_check")

        self.assertEqual(mods["claude"]["plasmoid"], "com.viviatech.claudeusage")
        self.assertEqual(mods["gemini"]["plasmoid"], "com.viviatech.geminiusage")
        self.assertLess(mods["claude"]["order"], mods["gemini"]["order"])
        # Gemini star style choice exists with both variants
        star = next(o for o in mods["gemini"]["schema"] if o["key"] == "star_style")
        self.assertEqual(star["default"], "iridescent")
        self.assertEqual([o["value"] for o in star["options"]], ["iridescent", "google4"])

    def test_game_keeper_keeps_the_controllers_former_id(self):
        self.assertEqual(modules.get("gamepad")["id"], "gamekeeper")
        self.assertEqual(modules.mode("gamekeeper", {"features": {"gamepad": "off"}}), "off")
        self.assertEqual(modules.mode("gamekeeper", {"features": {"gamekeeper": "on", "gamepad": "off"}}), "on")

    def test_a_unit_needs_its_own_capabilities(self):
        from unittest import mock
        gk = modules.get("gamekeeper")
        with mock.patch.object(caps, "found", return_value={"uinput": False, "steam": True}):
            self.assertTrue(modules.detected(gk))           # (Steam alone is enough for the module)
            self.assertFalse(modules.unit_wanted(gk, "atom-plasma-pad.service"))
            self.assertTrue(modules.unit_wanted(gk, "atom-plasma-gamekeeper.timer"))
            units = modules.module_units({"features": {"gamekeeper": "on"}})
            self.assertNotIn("atom-plasma-pad.service", units)
            self.assertIn("atom-plasma-gamekeeper-steam.path", units)
        with mock.patch.object(caps, "found", return_value={"uinput": False, "steam": False}):
            self.assertFalse(modules.detected(gk))

    def test_custom_user_module_discovery_and_bar_order(self):
        custom = modules.USER_DIR / "chatgpt"
        (custom / "plasmoid").mkdir(parents=True)
        (custom / "plasmoid/metadata.json").write_text('{"KPlugin":{"Id":"com.user.chatgpt"}}')
        (custom / "module.json").write_text(json.dumps({
            "id": "chatgpt",
            "name": "ChatGPT",
            "subtitle": "Codex usage meter",
            "bar_slot": "meters",
            "order": 30,
            "plasmoid": "com.user.chatgpt",
            "config": [{"key": "alerts", "label": "Alerts", "type": "bool", "default": True}],
        }))

        mods = {m["id"]: m for m in modules.discover()}
        self.assertIn("chatgpt", mods)
        self.assertEqual(mods["chatgpt"]["tier"], "user")
        self.assertFalse(mods["chatgpt"]["builtin"])
        self.assertTrue(mods["chatgpt"]["plasmoid_path"].endswith("plasmoid"))

        meters = panel.meter_plasmoids(include_disabled=True)
        self.assertEqual(meters, ["com.viviatech.claudeusage", "com.viviatech.geminiusage", "com.user.chatgpt"])
        tmpl = panel.bar_template(include_disabled=True)
        self.assertIn("com.user.chatgpt", tmpl)
        self.assertLess(tmpl.index("com.user.chatgpt"), tmpl.index("com.viviatech.sysstats"))

        ids = {
            panel.LAUNCHER: 1, panel.TASKS: 2, panel.SHELL: 3, panel.COLORIZER: 4,
            "com.viviatech.claudeusage": 5, "com.viviatech.geminiusage": 6, "com.user.chatgpt": 7,
            "com.viviatech.sysstats": 8, panel.STATUS: 9, panel.TILING: 10,
            "com.viviatech.session": 11, panel.CLOCK: 12,
            "expanding": 20, "small": [21, 22, 23, 24],
        }
        order = panel.order_for(ids)
        self.assertEqual(order[order.index(5):order.index(8) + 1], [5, 6, 7, 8])

    def test_toggle_mode_and_options_persist_and_sync_with_caps(self):
        self.assertFalse(modules.set_enabled("claude", False, apply_live=False))
        cfg = util.settings()
        self.assertFalse(modules.is_enabled("claude", cfg))
        self.assertEqual(modules.mode("claude", cfg), "off")
        self.assertFalse(caps.feature("claude", cfg))

        # Native tri-state mode syncs to both modules.<id> and features.<id>
        self.assertFalse(modules.set_mode("tv-focus", "off", apply_live=False))
        cfg = util.settings()
        self.assertEqual(modules.mode("tv_focus", cfg), "off")
        self.assertFalse(caps.feature("tv_focus", cfg))
        self.assertEqual(cfg["features"]["tv_focus"], "off")
        self.assertTrue(modules.set_mode("tv_focus", "auto", apply_live=False))
        cfg = util.settings()
        self.assertEqual(modules.mode("tv_focus", cfg), "auto")
        self.assertTrue(caps.feature("tv_focus", cfg))
        self.assertNotIn("enabled", cfg["modules"]["tv_focus"])

        # Legacy features.<id> still governs when modules.<id> is unset
        self.assertFalse(modules.is_enabled("room", {"features": {"room": "off"}}))
        self.assertTrue(modules.is_enabled("room", {"features": {"room": "on"}}))
        self.assertEqual(modules.is_enabled("room", {}), caps.found()["room_drivers"])
        self.assertTrue(modules.is_enabled("tv_focus", {}))

        # Desk flags driven declaratively by module manifests
        self.assertEqual(modules.desk_flags({"modules": {"claude": {"enabled": False}}})["clawd"], False)
        self.assertEqual(
            modules.desk_flags({"modules": {"claude": {"enabled": True, "config": {"clawd_desk": False}}}})["clawd"],
            False,
        )
        self.assertEqual(
            modules.desk_flags({"modules": {"claude": {"enabled": True, "config": {"clawd_desk": True}}}})["clawd"],
            True,
        )

        self.assertTrue(modules.set_enabled("gemini", True, apply_live=False))
        self.assertEqual(modules.set_option("gemini", "star_style", "google4", apply_live=False), "google4")
        self.assertEqual(modules.set_option("gemini", "ripples", "false", apply_live=False), False)

        gcfg = modules.module_config("gemini")
        self.assertEqual(gcfg["star_style"], "google4")
        self.assertFalse(gcfg["ripples"])
        self.assertTrue(gcfg["alerts"])

        with self.assertRaises(SystemExit):
            modules.set_option("gemini", "star_style", "neon_rainbow", apply_live=False)
        with self.assertRaises(SystemExit):
            modules.set_option("gemini", "nonexistent", "true", apply_live=False)
        with self.assertRaises(SystemExit):
            modules.set_mode("room", "maybe", apply_live=False)

    def test_generic_lifecycle_hooks_install_and_doctor(self):
        custom = modules.USER_DIR / "acme"
        custom.mkdir(parents=True)
        (custom / "setup.py").write_text(
            "import json, sys\n"
            "cmd = sys.argv[1]\n"
            "if cmd == 'install':\n"
            "    print(json.dumps({'done': ['acme installed'], 'blocked': [], 'notes': ['restart acme'], 'rewritten': ['/tmp/acme.json']}))\n"
            "elif cmd == 'doctor':\n"
            "    print(json.dumps([{'ok': True, 'what': 'acme healthy', 'fix': ''}]))\n"
            "else:\n"
            "    print(json.dumps({'done': [cmd]}))\n"
        )
        (custom / "module.json").write_text(json.dumps({
            "id": "acme",
            "name": "Acme",
            "default_enabled": True,
            "setup": "setup.py",
            "lifecycle": ["enable", "disable", "install", "doctor"],
        }))

        class FakePlan:
            dry = True
            done = []
            blocked = []

        plan = FakePlan()
        notes, rewritten = modules.run_install_hooks(plan, cfg={"modules": {"acme": {"enabled": True},
                                                                            "claude": {"enabled": False},
                                                                            "gemini": {"enabled": False}}})
        self.assertIn("acme installed", plan.done)
        self.assertIn("restart acme", notes)
        self.assertIn(Path("/tmp/acme.json"), rewritten)

        checks = modules.doctor_checks(cfg={"modules": {"acme": {"enabled": True},
                                                        "claude": {"enabled": False},
                                                        "gemini": {"enabled": False}}})
        self.assertIn((True, "acme healthy", ""), checks)

    def test_core_has_no_hardcoded_optional_module_branches(self):
        """Architectural boundary: Core must not hardcode optional module IDs or contain extracted optional assets."""
        forbidden = {
            ROOT / "atom/modules.py": ("claude", "gemini"),
            ROOT / "atom/panel.py": ("com.viviatech.claudeusage", "com.viviatech.geminiusage"),
            ROOT / "atom/install.py": ("cfg_claude", "cfg_gemini", "claude.SETTINGS"),
            ROOT / "atom/doctor.py": ("claude.missing", "gemini.missing", "atom-plasma-claude-usage"),
            ROOT / "atom/screens.py": ("clawd_desk", '"claude"'),
            ROOT / "qml/Atom/Shell.qml": ("claude:", "gemini:"),
            ROOT / "plasmoids/com.viviatech.desk/contents/ui/main.qml": ("ClaudeUsage", "ClaudeActivity", "ClaudeAsk", "Clawd", "update-check"),
            ROOT / "plasmoids/com.viviatech.desk/contents/ui/ClockWindow.qml": ("Clawd", "cachy-update", "clawdOn"),
            # Phase 3: Native Room connector must ship zero personal ports, headers, device names or Clawd presets
            ROOT / "qml/Atom/RoomLight.qml": ("48723", "48724", "X-Lamp", "X-Roomlight", "Bedside lamp", "Pixel screen", "LED strip", "roomlight"),
            ROOT / "qml/Atom/panels/Room.qml": ("48723", "48724", "Bedside lamp", "Pixel screen", "LED strip", "Clawd"),
            ROOT / "qml/Atom/panels/Control.qml": ("Bedside lamp", "Pixel screen", "LED strip"),
            ROOT / "plasmoids/com.viviatech.status/contents/ui/main.qml": ("Bedside lamp", "Pixel screen", "LED strip"),
            # Phase 4: AtomSettings must not hardcode optional module names
            ROOT / "qml/AtomSettings/AtomFeaturesPage.qml": ("Claude", "Gemini", "Clawd"),
            ROOT / "qml/AtomSettings/AtomDoorPage.qml": ("Claude", "Gemini", "Clawd"),
        }
        for path, needles in forbidden.items():
            text = path.read_text()
            for needle in needles:
                self.assertNotIn(needle, text, f"{path.relative_to(ROOT)} must not hardcode {needle!r}")

        # Phase 2 extraction invariants: optional modules live strictly under modules/<id>/
        self.assertFalse((ROOT / "atom/claude.py").exists())
        self.assertFalse((ROOT / "atom/gemini.py").exists())
        self.assertFalse((ROOT / "plasmoids/com.viviatech.claudeusage").exists())
        self.assertFalse((ROOT / "plasmoids/com.viviatech.geminiusage").exists())
        self.assertFalse((ROOT / "bin/update-check.py").exists())
        rice_files = [p.name for p in (ROOT / "qml/Rice").iterdir()]
        for name in rice_files:
            self.assertFalse(name.startswith(("Clawd", "Claude", "Gemini")),
                             f"qml/Rice/{name} belongs inside modules/, not Core Design System")

    def test_desk_overlays_discovery(self):
        ovs = modules.desk_overlays(cfg={"modules": {"claude": {"enabled": True}, "update_check": {"enabled": True}}})
        ids = [o["id"] for o in ovs]
        self.assertIn("claude", ids)
        self.assertIn("update_check", ids)
        for o in ovs:
            self.assertTrue(Path(o["qml"]).is_file(), o)
        # Disabling claude leaves update_check standalone overlay active
        ovs_uc = modules.desk_overlays(cfg={"modules": {"claude": {"enabled": False}, "update_check": {"enabled": True}}})
        self.assertEqual([o["id"] for o in ovs_uc], ["update_check"])


class GeminiHooks(unittest.TestCase):
    def test_plan_fresh_idempotent_and_remove(self):
        text, done = gemini.plan("", enabled=True)
        self.assertTrue(done)
        data = json.loads(text)
        self.assertIn(gemini.HOOK_NAME, data)
        spec = data[gemini.HOOK_NAME]
        self.assertIn("PreInvocation", spec)
        self.assertIn("PostToolUse", spec)
        self.assertIn("Stop", spec)
        # Never register PreToolUse so permission prompts are untouched
        self.assertNotIn("PreToolUse", spec)

        # Idempotent
        self.assertEqual(gemini.plan(text, enabled=True), (None, []))

        # Preserves unrelated user hooks when adding/removing
        data["my-linter"] = {"PostToolUse": [{"matcher": "run_command", "hooks": [{"command": "./lint.sh"}]}]}
        removed, rdone = gemini.plan(json.dumps(data), enabled=False)
        self.assertTrue(rdone)
        after = json.loads(removed)
        self.assertNotIn(gemini.HOOK_NAME, after)
        self.assertIn("my-linter", after)

    def test_invalid_json_raises(self):
        with self.assertRaises(ValueError):
            gemini.plan("[1, 2]")

    def test_hook_script_writes_activity_and_outputs_json(self):
        tmp = Path(tempfile.mkdtemp())
        env = dict(os.environ, HOME=str(tmp))
        payload = json.dumps({"toolCall": {"name": "run_command"}, "modelName": "gemini-4-neon"})
        res = subprocess.run(
            ["bash", str(ROOT / "modules/gemini/bin/gemini-hook.sh"), "post"],
            input=payload, text=True, capture_output=True, env=env, check=True,
        )
        self.assertEqual(json.loads(res.stdout.strip()), {})
        act = json.loads((tmp / ".cache/gemini/activity.json").read_text())
        self.assertEqual(act["event"], "post")
        self.assertEqual(act["tool"], "run_command")
        self.assertEqual(act["model"], "gemini-4-neon")
        self.assertGreater(act["ts"], 0)

    def test_hook_script_works_without_jq(self):
        tmp = Path(tempfile.mkdtemp())
        # Build a minimal PATH with bash, python3, cat, mkdir, date, mv — explicitly excluding jq
        no_jq_bin = tmp / "bin"
        no_jq_bin.mkdir()
        for cmd in ("bash", "python3", "cat", "mkdir", "date", "mv"):
            src = shutil.which(cmd)
            if src:
                (no_jq_bin / cmd).symlink_to(src)
        env = dict(os.environ, HOME=str(tmp), PATH=str(no_jq_bin))
        payload = json.dumps({"toolCall": {"name": "run_command"}, "modelName": "gemini-4-neon"})
        res = subprocess.run(
            ["bash", str(ROOT / "modules/gemini/bin/gemini-hook.sh"), "post"],
            input=payload, text=True, capture_output=True, env=env, check=True,
        )
        self.assertEqual(json.loads(res.stdout.strip()), {})
        act = json.loads((tmp / ".cache/gemini/activity.json").read_text())
        self.assertEqual(act["event"], "post")
        self.assertEqual(act["tool"], "run_command")
        self.assertEqual(act["model"], "gemini-4-neon")
        self.assertGreater(act["ts"], 0)


class GeminiAlerts(unittest.TestCase):
    def test_parses_t3_and_local_and_picks_newer(self):
        tmp = Path(tempfile.mkdtemp())
        saved = (gem_alerts.T3_CACHE, gem_alerts.LOCAL_CACHE, gem_alerts.SETTINGS)
        try:
            gem_alerts.T3_CACHE = tmp / "antigravity.json"
            gem_alerts.LOCAL_CACHE = tmp / "gemini-usage.json"
            gem_alerts.SETTINGS = tmp / "settings.json"
            t1 = "2026-11-24T22:00:00.000Z"
            r5 = "2026-11-25T02:00:00.000Z"
            gem_alerts.T3_CACHE.write_text(json.dumps({
                "usageLimits": {
                    "checkedAt": t1,
                    "windows": [
                        {"id": "3p-5h", "usedPercent": 10},
                        {"id": "gemini-5h", "usedPercent": 45.7, "resetsAt": r5},
                        {"id": "gemini-weekly", "usedPercent": 36.6, "resetsAt": "2026-11-30T20:00:00.000Z"},
                    ],
                }
            }))
            wins = gem_alerts.newest()
            self.assertEqual([w[0] for w in wins], ["gemini-5h", "gemini-weekly"])
            self.assertAlmostEqual(wins[0][2], 45.7)
            self.assertEqual(wins[0][3], datetime(2026, 11, 25, 2, 0, tzinfo=timezone.utc).timestamp())

            # Newer local cache wins
            t2 = int(datetime(2026, 11, 24, 22, 10, tzinfo=timezone.utc).timestamp())
            gem_alerts.LOCAL_CACHE.write_text(json.dumps({
                "updated": t2,
                "five_hour": {"used_percentage": 84, "resets_at": t2 + 3600},
            }))
            wins2 = gem_alerts.newest()
            self.assertEqual(wins2[0][0], "gemini-5h")
            self.assertEqual(wins2[0][2], 84.0)

            # Settings disable alerts cleanly
            gem_alerts.SETTINGS.write_text(json.dumps({"modules": {"gemini": {"enabled": True, "config": {"alerts": False}}}}))
            self.assertFalse(gem_alerts._alerts_enabled())
            gem_alerts.SETTINGS.write_text(json.dumps({"modules": {"gemini": {"enabled": False, "config": {"alerts": True}}}}))
            self.assertFalse(gem_alerts._alerts_enabled())
        finally:
            gem_alerts.T3_CACHE, gem_alerts.LOCAL_CACHE, gem_alerts.SETTINGS = saved


class T3ActivityProbe(unittest.TestCase):
    def test_detects_running_and_completed_runs(self):
        import sqlite3
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "statev2.sqlite"
        con = sqlite3.connect(db)
        con.execute(
            "CREATE TABLE orchestration_v2_projection_runs "
            "(run_id TEXT, provider TEXT, status TEXT, requested_at TEXT, completed_at TEXT)"
        )
        now = datetime(2026, 11, 24, 23, 0, 0, tzinfo=timezone.utc)
        con.execute(
            "INSERT INTO orchestration_v2_projection_runs VALUES ('r1', 'antigravity', 'running', ?, NULL)",
            ("2026-11-24T22:59:30.000Z",),
        )
        con.execute(
            "INSERT INTO orchestration_v2_projection_runs VALUES ('r2', 'antigravity', 'completed', ?, ?)",
            ("2026-11-24T22:50:00.000Z", "2026-11-24T22:52:00.000Z"),
        )
        con.execute(
            "INSERT INTO orchestration_v2_projection_runs VALUES ('r3', 'claudeAgent', 'running', ?, NULL)",
            ("2026-11-24T22:59:45.000Z",),
        )
        con.commit()
        con.close()

        res = t3_act.query("antigravity", db_path=db, now=now.timestamp())
        self.assertEqual(res["running"], 1)
        self.assertEqual(res["status"], "running")

        # Stale run > 2 hours old is ignored
        res_stale = t3_act.query("antigravity", db_path=db, now=now.timestamp() + 3 * 3600)
        self.assertEqual(res_stale["running"], 0)
        self.assertEqual(res_stale["status"], "idle")

        # Missing DB cleanly returns idle
        res_missing = t3_act.query("antigravity", db_path=tmp / "nope.sqlite", now=now.timestamp())
        self.assertEqual(res_missing["running"], 0)


class NamespaceMigrationAndBranding(unittest.TestCase):
    def test_namespace_v4_migration(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = tmp / ".config"
            cfg.mkdir()
            applets = cfg / "plasma-org.kde.plasma.desktop-appletsrc"
            applets.write_text(
                "[Containments][1][Applets][2]\n"
                "plugin=com.legacy.launcher\n"
                "[Containments][1][Applets][3]\n"
                "plugin=com.legacy.clock\n"
                "[Containments][1][Applets][4]\n"
                "plugin=com.viviatech.status\n"
                "[Containments][1][Applets][5]\n"
                "plugin=org.kde.plasma.panelspacer\n"
                "[Containments][1][Applets][6]\n"
                "plugin=com.user.chatgpt\n"
            )
            kdeglobals = cfg / "kdeglobals"
            kdeglobals.write_text("[KDE]\nLookAndFeelPackage=com.legacy.rice\n")
            ksplashrc = cfg / "ksplashrc"
            ksplashrc.write_text("[KSplash]\nTheme=com.legacy.rice\n")
            kwinrc = cfg / "kwinrc"
            kwinrc.write_text("[Wayland]\nInputMethod=/home/user/.local/share/applications/org.legacy.atom-pad-im.desktop\n")

            self.assertEqual(migrate.VERSION, 4)
            migrate.namespace_v4(config_dir=cfg)

            applets_after = applets.read_text()
            self.assertIn("plugin=com.viviatech.launcher", applets_after)
            self.assertIn("plugin=com.viviatech.clock", applets_after)
            self.assertIn("plugin=com.viviatech.status", applets_after)
            self.assertIn("plugin=org.kde.plasma.panelspacer", applets_after)
            self.assertIn("plugin=com.user.chatgpt", applets_after)
            self.assertNotIn("com.legacy.", applets_after)
            self.assertEqual(kdeglobals.read_text(), "[KDE]\nLookAndFeelPackage=com.viviatech.rice\n")
            self.assertEqual(ksplashrc.read_text(), "[KSplash]\nTheme=com.viviatech.rice\n")
            self.assertEqual(
                kwinrc.read_text(),
                "[Wayland]\nInputMethod=/home/user/.local/share/applications/org.viviatech.atom-pad-im.desktop\n",
            )

            # Idempotent on already-migrated files
            migrate.namespace_v4(config_dir=cfg)
            self.assertEqual(applets.read_text(), applets_after)

            # Full upgrade() advances state-version from 3 to 4
            state_dir = tmp / "state"
            state_dir.mkdir()
            vfile = state_dir / "state-version"
            vfile.write_text("3\n")
            orig_vfile, orig_home = migrate.VERSION_FILE, util.HOME
            try:
                migrate.VERSION_FILE = vfile
                util.HOME = tmp
                migrate.upgrade([], [])
                self.assertEqual(vfile.read_text().strip(), "4")
            finally:
                migrate.VERSION_FILE, util.HOME = orig_vfile, orig_home

    def test_install_unlinks_stale_repo_symlinks_only(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            plasmoids_dir = tmp / "plasmoids"
            plasmoids_dir.mkdir()
            # Broken symlink pointing inside ROOT/plasmoids -> removed
            stale = plasmoids_dir / "com.legacy.launcher"
            stale.symlink_to(ROOT / "plasmoids/com.legacy.launcher")
            # Valid symlink pointing inside ROOT/plasmoids -> kept
            valid = plasmoids_dir / "com.viviatech.launcher"
            valid.symlink_to(ROOT / "plasmoids/com.viviatech.launcher")
            # Broken symlink pointing elsewhere -> left alone
            unrelated = plasmoids_dir / "com.other.widget"
            unrelated.symlink_to(tmp / "nonexistent/com.other.widget")

            plan = install.Plan(dry=False)
            plan.unlink_stale(plasmoids_dir, ROOT / "plasmoids")
            self.assertFalse(stale.is_symlink())
            self.assertTrue(valid.is_symlink())
            self.assertTrue(unrelated.is_symlink())
            self.assertEqual(plan.done, [f"unlink stale {stale}"])

    def test_viviatech_branding_and_no_legacy_personal_refs(self):
        import base64
        import re

        for d in sorted((ROOT / "plasmoids").iterdir()):
            if not d.is_dir():
                continue
            self.assertTrue(d.name.startswith("com.viviatech."), d.name)
            kp = json.loads((d / "metadata.json").read_text())["KPlugin"]
            self.assertEqual(kp["Id"], d.name)
            self.assertEqual(kp["Authors"], [{"Name": "ViVia Technologies"}])
            self.assertEqual(kp["Website"], "https://viviatechnologies.com/atom/")

        lnf_dirs = [d for d in (ROOT / "lnf").iterdir() if d.is_dir()]
        self.assertEqual([d.name for d in lnf_dirs], ["com.viviatech.rice"])
        kp = json.loads((lnf_dirs[0] / "metadata.json").read_text())["KPlugin"]
        self.assertEqual(kp["Id"], "com.viviatech.rice")
        self.assertEqual(kp["Authors"], [{"Name": "ViVia Technologies"}])
        self.assertEqual(kp["Website"], "https://viviatechnologies.com/atom/")

        if (ROOT / ".git").exists():
            tokens = [base64.b64decode(b).decode() for b in (b"emlub3h4", b"c2FtaXI=")]
            pat = re.compile("|".join(tokens), re.IGNORECASE)
            tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
            hits = []
            for rel in tracked:
                p = ROOT / rel
                if not p.is_file():
                    continue
                try:
                    txt = p.read_text()
                except UnicodeDecodeError:
                    continue
                if pat.search(txt):
                    hits.append(rel)
            self.assertEqual(hits, [], f"Legacy personal references remain in: {hits}")


if __name__ == "__main__":
    unittest.main()
