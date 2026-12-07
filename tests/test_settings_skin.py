"""Unit tests for Atom Settings' Python pieces: skin generator (`atom/settings_skin.py`),
`bin/systemsettings` wrapper routing/fallback, and `atom/install.py` dry-run masking."""
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from atom import install, settings_skin, tokens  # noqa: E402


DARK_PALETTE = dict(tokens.FALLBACK, _scheme="dark", _wallpaper="/tmp/neon.jpg")
LIGHT_PALETTE = dict(
    tokens.FALLBACK,
    _scheme="light",
    _wallpaper="/tmp/day.jpg",
    surface="#f4f5f8",
    surface_lowest="#ffffff",
    surface_low="#eceef3",
    surface_container="#e5e8f0",
    surface_high="#dce0ea",
    background="#f4f5f8",
    on_surface="#181b26",
    on_surface_variant="#4a5166",
    primary="#3b6ef5",
    on_primary="#ffffff",
)


class SettingsSkinTests(unittest.TestCase):
    def test_union_css_dark_and_light(self):
        dark_css = settings_skin.union_css(DARK_PALETTE)
        light_css = settings_skin.union_css(LIGHT_PALETTE)
        self.assertIn(f'@import "{settings_skin.BREEZE_CSS}";', dark_css)
        self.assertIn("--highlight-color: rgba(122, 162, 247, 1);", dark_css)
        self.assertIn("--combobox-popup-background-color: rgba(36, 40, 59, 1);", dark_css)
        self.assertIn("--highlight-color: rgba(59, 110, 245, 1);", light_css)
        self.assertIn("--combobox-popup-background-color: rgba(244, 245, 248, 1);", light_css)
        self.assertNotEqual(dark_css, light_css)

    def test_glass_scheme_makes_only_window_and_view_transparent(self):
        text = settings_skin.glass_scheme(DARK_PALETTE)
        self.assertIn("ColorScheme=AtomGlass", text)
        section = ""
        checked = {"[Colors:Window]": 0, "[Colors:View]": 0, "[Colors:Button]": 0, "[Colors:Selection]": 0}
        for line in text.splitlines():
            if line.startswith("["):
                section = line
            elif line.startswith("Background") and "=" in line:
                val = line.split("=", 1)[1]
                if section in ("[Colors:Window]", "[Colors:View]"):
                    self.assertTrue(val.endswith(",0"), f"{section} {line} should be transparent")
                    self.assertEqual(val.count(","), 3)
                    checked[section] += 1
                elif section in checked:
                    self.assertEqual(val.count(","), 2, f"{section} {line} should stay opaque")
                    checked[section] += 1
        for sec, count in checked.items():
            self.assertEqual(count, 2, f"expected 2 Background keys in {sec}")

    def test_apply_writes_files_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            u_dir = Path(tmp) / "union/styles/atom"
            s_path = Path(tmp) / "atom-settings-glass.colors"
            self.assertTrue(settings_skin.apply(DARK_PALETTE, union_dir=u_dir, scheme_path=s_path))
            self.assertTrue((u_dir / "metadata.json").is_file())
            self.assertTrue((u_dir / "contents/css/style.css").is_file())
            self.assertTrue(s_path.is_file())
            meta = json.loads((u_dir / "metadata.json").read_text())
            self.assertEqual(meta["input-type"], "css")
            self.assertEqual(meta["name"], "Atom")
            # Second run with identical palette does not rewrite anything
            self.assertFalse(settings_skin.apply(DARK_PALETTE, union_dir=u_dir, scheme_path=s_path))
            # Switching to light palette triggers update
            self.assertTrue(settings_skin.apply(LIGHT_PALETTE, union_dir=u_dir, scheme_path=s_path))


class SystemSettingsWrapperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.atom_bin = root / "fake-atom-settings"
        self.kde_bin = root / "fake-kde-systemsettings"
        for p, tag in ((self.atom_bin, "ATOM"), (self.kde_bin, "KDE")):
            p.write_text(f"#!/bin/sh\nprintf '%s:%s\\n' '{tag}' \"$*\"\n")
            p.chmod(p.stat().st_mode | stat.S_IXUSR)
        self.wrapper = ROOT / "bin/systemsettings"

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *args, atom_bin=None):
        env = dict(os.environ)
        env["ATOM_SETTINGS_BIN"] = str(self.atom_bin if atom_bin is None else atom_bin)
        env["KDE_SYSTEMSETTINGS_BIN"] = str(self.kde_bin)
        r = subprocess.run([str(self.wrapper), *args], capture_output=True, text=True, env=env, check=True)
        return r.stdout.strip()

    def test_routes_normal_calls_to_atom_settings(self):
        self.assertEqual(self._run(), "ATOM:")
        self.assertEqual(self._run("kcm_kscreen"), "ATOM:kcm_kscreen")
        self.assertEqual(self._run("--group", "hardware"), "ATOM:--group hardware")
        self.assertEqual(self._run("--search", "night"), "ATOM:--search night")
        self.assertEqual(self._run("--no-skin", "kcm_keyboard"), "ATOM:--no-skin kcm_keyboard")

    def test_falls_back_to_kde_systemsettings(self):
        self.assertEqual(self._run("--kde"), "KDE:")
        self.assertEqual(self._run("--kde", "kcm_kscreen"), "KDE:kcm_kscreen")
        self.assertEqual(self._run("--list"), "KDE:--list")
        self.assertEqual(self._run("kcm_kscreen", "extra"), "KDE:kcm_kscreen extra")
        self.assertEqual(self._run("--group"), "KDE:--group")
        self.assertEqual(self._run("kcm_kscreen", atom_bin=Path(self.tmp.name) / "missing"), "KDE:kcm_kscreen")


class InstallMaskingDryRunTests(unittest.TestCase):
    def test_systemsettings_desktop_entry(self):
        text = install.systemsettings_desktop()
        self.assertIn("X-AtomPlasma=true", text)
        self.assertIn("Name=Settings", text)
        self.assertIn("X-KDE-Shortcuts=Tools,Meta+I", text)
        self.assertIn("kcm_kscreen", text)

    def test_dry_run_plans_masking_without_writing_or_clobbering(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            apps = home / ".local/share/applications"
            wrapper = home / ".local/bin/systemsettings"
            atom_bin = home / ".local/bin/atom-settings"
            p = install.Plan(dry=True)
            p.link(wrapper, ROOT / "bin/systemsettings")
            p.write(apps / "systemsettings.desktop", install.systemsettings_desktop(), ours_marker="X-AtomPlasma")
            self.assertEqual(p.blocked, [])
            self.assertTrue(any("systemsettings" in line for line in p.done))
            self.assertTrue(any("systemsettings.desktop" in line for line in p.done))
            # Dry run wrote nothing
            self.assertFalse(wrapper.exists())
            self.assertFalse((apps / "systemsettings.desktop").exists())

            # Non-Atom desktop file in the way is blocked, not overwritten
            apps.mkdir(parents=True, exist_ok=True)
            (apps / "systemsettings.desktop").write_text("[Desktop Entry]\nName=Custom\n")
            p2 = install.Plan(dry=True)
            p2.write(apps / "systemsettings.desktop", install.systemsettings_desktop(), ours_marker="X-AtomPlasma")
            self.assertEqual(len(p2.blocked), 1)
            self.assertIn("isn't ours", p2.blocked[0])

            # settings_stale detects missing binary
            with mock.patch.object(install, "SETTINGS_BIN", atom_bin):
                if (ROOT / "pkg/atom-settings/CMakeLists.txt").exists():
                    self.assertTrue(install.settings_stale())


if __name__ == "__main__":
    unittest.main()
