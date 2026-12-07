"""Tests for KWin script cache-bypassing reload, Bus connectivity detection, and updater daemon refresh."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from atom import kwin, updater


def _cp(stdout="", returncode=0):
    return subprocess.CompletedProcess(["stub"], returncode, stdout=stdout, stderr="")


class KWinScriptReload(unittest.TestCase):
    def _make_script_pkg(self, root, name="rice_islands", qml="Item {}"):
        pkg = root / "kwin" / name
        (pkg / "contents/ui").mkdir(parents=True, exist_ok=True)
        (pkg / "metadata.json").write_text(json.dumps({
            "KPackageStructure": "KWin/Script",
            "X-Plasma-API": "declarativescript",
            "X-Plasma-MainScript": "ui/main.qml",
        }))
        (pkg / "contents/ui/main.qml").write_text(qml)
        return pkg

    def test_stage_script_hashes_content_and_cleans_old_copies(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            stage = Path(td) / "runtime" / "atom-kwin"
            pkg = self._make_script_pkg(root, qml="Item { property int v: 1 }")
            stage.mkdir(parents=True)
            stale_flat = stage / "rice_islands-old.qml"
            stale_flat.write_text("old")
            with mock.patch.object(kwin, "ROOT", root), mock.patch.object(kwin, "_stage_root", return_value=stage):
                first, api = kwin._stage_script("rice_islands")
                self.assertEqual(api, "declarativescript")
                self.assertTrue(first.is_file())
                self.assertEqual(first.name, "main.qml")
                self.assertFalse(stale_flat.exists())

                (pkg / "contents/ui/main.qml").write_text("Item { property int v: 2 }")
                second, _ = kwin._stage_script("rice_islands")
                self.assertNotEqual(first, second)
                self.assertTrue(second.is_file())
                self.assertFalse(first.parent.exists())

    def test_start_scripts_reload_unloads_loads_staged_then_starts(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            stage = Path(td) / "runtime" / "atom-kwin"
            self._make_script_pkg(root, qml="Item { property int v: 1 }")
            calls = []

            def fake_run(*cmd, **kw):
                calls.append(cmd)
                return _cp("2\n")

            with mock.patch.object(kwin, "ROOT", root), \
                 mock.patch.object(kwin, "_stage_root", return_value=stage), \
                 mock.patch.object(kwin.kde, "kde_set"), \
                 mock.patch.object(kwin.util, "run", side_effect=fake_run):
                kwin.start_scripts(reload=True)

            methods = [c[3] for c in calls]
            self.assertEqual(methods, [
                "org.kde.kwin.Scripting.unloadScript",
                "org.kde.kwin.Scripting.loadDeclarativeScript",
                "org.kde.kwin.Scripting.start",
            ])
            load_call = calls[1]
            self.assertTrue(load_call[4].startswith(str(stage)))
            self.assertTrue(load_call[4].endswith("/ui/main.qml"))
            self.assertEqual(load_call[5], "rice_islands")

    def test_islands_connected(self):
        with mock.patch.object(kwin.util, "run", return_value=_cp('{"screen":"DP-3","pointer":"DP-3"}\n')):
            self.assertTrue(kwin.islands_connected())
        with mock.patch.object(kwin.util, "run", return_value=_cp("null\n")):
            self.assertFalse(kwin.islands_connected())
        with mock.patch.object(kwin.util, "run", return_value=_cp("not-json\n")):
            self.assertFalse(kwin.islands_connected())
        with mock.patch.object(kwin.util, "run", return_value=_cp("", returncode=1)):
            self.assertIsNone(kwin.islands_connected())

    def test_scripts_need_reload_states(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            stage = Path(td) / "runtime" / "atom-kwin"
            pkg = self._make_script_pkg(root, qml="Item { property int v: 1 }")
            now = time.time()
            qml_path = pkg / "contents/ui/main.qml"
            os.utime(qml_path, (now - 100, now - 100))

            with mock.patch.object(kwin, "ROOT", root), mock.patch.object(kwin, "_stage_root", return_value=stage):
                # Not loaded in KWin -> False
                with mock.patch.object(kwin.util, "run", return_value=_cp("false\n")):
                    self.assertFalse(kwin.scripts_need_reload(force=True))

                # Loaded, KWin started after file mtime, connected -> False
                with mock.patch.object(kwin.util, "run", return_value=_cp("true\n")), \
                     mock.patch.object(kwin, "islands_connected", return_value=True), \
                     mock.patch.object(kwin, "_kwin_started_at", return_value=now):
                    self.assertFalse(kwin.scripts_need_reload())
                    # Force (e.g. Atom.Native rebuilt) -> True
                    self.assertTrue(kwin.scripts_need_reload(force=True))

                # Loaded, Bus 'bar' empty (disconnected) -> True
                with mock.patch.object(kwin.util, "run", return_value=_cp("true\n")), \
                     mock.patch.object(kwin, "islands_connected", return_value=False), \
                     mock.patch.object(kwin, "_kwin_started_at", return_value=now):
                    self.assertTrue(kwin.scripts_need_reload())

                # Source modified after KWin started -> True until staged for this digest
                os.utime(qml_path, (now + 50, now + 50))
                with mock.patch.object(kwin.util, "run", return_value=_cp("true\n")), \
                     mock.patch.object(kwin, "islands_connected", return_value=True), \
                     mock.patch.object(kwin, "_kwin_started_at", return_value=now):
                    self.assertTrue(kwin.scripts_need_reload())
                    kwin._stage_script("rice_islands")
                    self.assertFalse(kwin.scripts_need_reload())
                    # Edited again after staging -> True
                    qml_path.write_text("Item { property int v: 2 }")
                    self.assertTrue(kwin.scripts_need_reload())

    def test_updater_running_daemons_skips_oneshots_and_updater(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            (root / "systemd").mkdir(parents=True)
            (root / "systemd/atom-plasma-displayd.service").write_text("[Service]\nExecStart=/bin/true\n")
            (root / "systemd/atom-plasma-rgb.service").write_text("[Service]\nType=oneshot\nExecStart=/bin/true\n")
            (root / "systemd/atom-plasma-updater.service").write_text("[Service]\nType=oneshot\nExecStart=/bin/true\n")
            mod_svc = root / "modules/demo/systemd/atom-plasma-demo.service"
            mod_svc.parent.mkdir(parents=True)
            mod_svc.write_text("[Service]\nExecStart=/bin/true\n")

            def fake_run(*cmd, **kw):
                unit = cmd[-1]
                return _cp("active\n" if unit in ("atom-plasma-displayd.service", "atom-plasma-demo.service") else "inactive\n")

            with mock.patch.object(updater, "ROOT", root), \
                 mock.patch("atom.modules.discover", return_value=[{"systemd_paths": [str(mod_svc)]}]), \
                 mock.patch.object(updater.util, "run", side_effect=fake_run):
                self.assertEqual(updater._running_daemons(),
                                 ["atom-plasma-displayd.service", "atom-plasma-demo.service"])


if __name__ == "__main__":
    unittest.main()
