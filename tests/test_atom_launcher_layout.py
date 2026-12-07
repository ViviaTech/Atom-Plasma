"""Offscreen geometric non-overlap tests for Atom's launcher layout (Layout.js + Caption.qml).

Verifies that across TV (65" 4K @2.25, high launcher.size), laptop, 720p, compact 4:3, tiny 800x600,
portrait, reference 1440p, and 4K extreme scales, the left Caption (even with long unbreakable names
and descriptions) NEVER overlaps the right Atom rings/icons, and the Atom NEVER overlaps TopBar,
bottom Hints, or the right screen edge.
"""
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class AtomLauncherLayout(unittest.TestCase):
    def test_no_overlap_across_resolutions_and_scales(self):
        env = dict(
            os.environ,
            QT_QPA_PLATFORM="offscreen",
            QT_FORCE_STDERR_LOGGING="1",
            QML_IMPORT_PATH=f"{ROOT / 'qml'}:{Path.home() / '.local/lib/qt6/qml'}",
        )
        r = subprocess.run(
            ["qml6", str(ROOT / "tests/qml/atom_launcher_layout.qml")],
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
        self.assertEqual(r.returncode, 0, f"qml6 failed:\n{r.stderr}")
        self.assertIn("layout summary failed=0", r.stderr, f"layout failures:\n{r.stderr}")
        self.assertNotIn("layout FAIL", r.stderr, f"layout failures:\n{r.stderr}")
        self.assertIn("layout ok tv-65", r.stderr)
        self.assertIn("layout ok laptop", r.stderr)
        self.assertIn("layout ok 4k-huge", r.stderr)


if __name__ == "__main__":
    unittest.main()
