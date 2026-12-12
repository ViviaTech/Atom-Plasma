"""Game Keeper (atom/gamekeeper): launch profiles, the watcher, Steam's files, Proton builds. Runs in a
throwaway HOME (GK_HOME), never the real Steam."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="gk-test-")
os.environ["GK_HOME"] = TMP
os.environ["GK_STEAM_ROOT"] = os.path.join(TMP, "steam")
os.environ["GK_NO_NOTIFY"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from atom.gamekeeper import check, cli, launch, options, paths, profiles, proton, steam  # noqa: E402

LOCALCONFIG = '''"UserLocalConfigStore"
{
	"Software"
	{
		"Valve"
		{
			"Steam"
			{
				"apps"
				{
					"3513350"
					{
						"LaunchOptions"		"PROTON_ENABLE_WAYLAND=1 game-performance %command%"
						"LastPlayed"		"1796944737"
					}
					"4508340"
					{
						"LastPlayed"		"1792792940"
					}
				}
			}
		}
	}
	"apps"
	{
		"3513350"
		{
			"LaunchOptions"		"decoy"
		}
	}
}
'''


class Versions(unittest.TestCase):
    def test_vbelow(self):
        self.assertTrue(proton.vbelow("3.1.0", "3.2"))
        self.assertFalse(proton.vbelow("3.2", "3.2.0"))
        self.assertFalse(proton.vbelow("3.10", "3.2"))
        self.assertTrue(proton.vbelow("dwproton-11.0-14", "dwproton-11.0-18"))
        self.assertFalse(proton.vbelow("dwproton-11.0-18", "dwproton-11.0-18"))

    def test_dll_version(self):
        f = Path(TMP, "d3d12core.dll")
        f.write_bytes(b"MZ\x00junk\x001.2\x00\x003.1.0\x00more\x004.5.6\x00")
        self.assertEqual(proton._dll_version(f), "3.1.0")


class Rules(unittest.TestCase):
    DATA = {
        "defaults": {"performance": True, "session_log": True},
        "games": {"3513350": {
            "env": {"PROTON_ENABLE_WAYLAND": "1"},
            "fps_log": True,
            "rules": [
                {"why": "heap", "if_gpu": "nvidia", "if_vkd3d_below": "3.2",
                 "env": {"VKD3D_CONFIG": "descriptor_heap"}},
                {"why": "future", "if_moon_phase": "full", "env": {"X": "1"}},
            ]}},
    }

    def test_rule_applies_on_old_vkd3d(self):
        env, notes, opts = profiles.plan(self.DATA, "3513350", {"gpu": "nvidia", "vkd3d": "3.1.0"})
        self.assertEqual(env["VKD3D_CONFIG"], "descriptor_heap")
        self.assertNotIn("X", env)  # unknown test fails closed
        self.assertTrue(opts["fps_log"] and opts["performance"])

    def test_rule_drops_on_new_vkd3d_or_amd(self):
        for ctx in ({"gpu": "nvidia", "vkd3d": "3.2.0"}, {"gpu": "amd", "vkd3d": "3.1.0"},
                    {"gpu": "nvidia"}):
            env, _, _ = profiles.plan(self.DATA, "3513350", ctx)
            self.assertNotIn("VKD3D_CONFIG", env, ctx)

    def test_unknown_game_gets_defaults_only(self):
        env, notes, opts = profiles.plan(self.DATA, "999", {"gpu": "nvidia", "vkd3d": "3.1.0"})
        self.assertEqual(env, {})
        self.assertFalse(opts["fps_log"])

    def test_user_values_win_and_lists_merge(self):
        env, applied, kept = profiles.apply_env(
            {"PROTON_ENABLE_WAYLAND": "0", "VKD3D_CONFIG": "dxr"},
            {"PROTON_ENABLE_WAYLAND": "1", "VKD3D_CONFIG": "descriptor_heap", "NEW": "1"})
        self.assertEqual(env["PROTON_ENABLE_WAYLAND"], "0")
        self.assertEqual(kept, {"PROTON_ENABLE_WAYLAND": "0"})
        self.assertEqual(env["VKD3D_CONFIG"], "dxr,descriptor_heap")
        self.assertEqual(env["NEW"], "1")

    def test_default_profiles_parse(self):
        import tomllib
        text = profiles.DEFAULT_FILE.read_text()
        self.assertEqual(tomllib.loads(text), {})       # (nobody's games: the example is commented out)
        example = text.split("# Example:\n", 1)[1]
        data = tomllib.loads("\n".join(l[2:] if l.startswith("# ") else "" for l in example.splitlines()))
        env, notes, _ = profiles.plan(data, "3513350", {"gpu": "nvidia", "vkd3d": "3.1.0"})
        self.assertEqual(env.get("VKD3D_CONFIG"), "descriptor_heap")


class Vdf(unittest.TestCase):
    def test_replace_only_the_steam_apps_block(self):
        new = steam.set_launch_options_text(LOCALCONFIG, "3513350", '/x/gamekeeper run %command% -a "b"')
        b = steam.find_app_block(new, "3513350")
        self.assertEqual(b["launch"][2], '/x/gamekeeper run %command% -a "b"')
        self.assertIn('"decoy"', new)
        self.assertEqual(new.count("LaunchOptions"), 2)

    def test_insert_when_missing(self):
        new = steam.set_launch_options_text(LOCALCONFIG, "4508340", "A=1 %command%")
        self.assertEqual(steam.find_app_block(new, "4508340")["launch"][2], "A=1 %command%")
        self.assertIn('\t\t\t\t\t\t"LaunchOptions"\t\t"A=1 %command%"', new)

    def test_missing_app(self):
        self.assertIsNone(steam.set_launch_options_text(LOCALCONFIG, "1", "x"))


class ShaderLog(unittest.TestCase):
    LOG = """[2026-12-10 16:47:38] Starting processing job for app 3513350!
[2026-12-10 16:47:43] Still replaying 3513350 (33%, 0/459510).
[2026-12-10 16:48:13] Still replaying 3513350 (33%, 4228/463798).
[2026-12-10 16:48:20] [ App ID 3513350 ] fossilize_replay wait() returned exit code -10, is_process_complete() returned 0.  Considering it killed.
[2026-12-10 23:18:57] Processing NVIDIA cache file at /h/steamapps/shadercache/570/nvidiav1/GLCache/a/b/x.toc.
[2026-12-10 23:18:58] Mismatching key! Entry 10/20.
[2026-12-10 23:18:58] Mismatching key! Entry 11/20.
[2026-12-10 23:19:00] Starting processing job for app 570!
[2026-12-10 23:29:00] [ App ID 570 ] fossilize_replay completed, remove from build queue.
"""

    def test_parse(self):
        mism, replay, cur = steam.parse_shader_log(self.LOG)
        self.assertEqual(mism, {"570": 2})
        self.assertEqual(replay["3513350"]["state"], "skipped")
        self.assertEqual(replay["3513350"]["done"], 4228)
        self.assertEqual(replay["570"]["state"], "completed")


class Adopt(unittest.TestCase):
    def test_split(self):
        env, perf, rest = cli.split_launch_options("PROTON_ENABLE_WAYLAND=1 A='x y' game-performance %command% -dx11")
        self.assertEqual(env, {"PROTON_ENABLE_WAYLAND": "1", "A": "x y"})
        self.assertTrue(perf)
        self.assertEqual(rest, ["%command%", "-dx11"])

    def test_bare_args_are_game_args(self):
        self.assertEqual(cli.split_launch_options("-dx11")[2], ["%command%", "-dx11"])
        self.assertEqual(cli.split_launch_options("")[2], ["%command%"])


class EnvFile(unittest.TestCase):
    def test_off_takes_only_its_block_away(self):
        mine = "MY_VAR=1\n"
        t = check.env_file_text(mine)
        self.assertIn("SKIP_CLEANUP", t)
        self.assertEqual(check.env_file_text(t, on=False), mine)

    def test_an_older_marker_is_replaced_not_doubled(self):
        old = ("# >>> gamekeeper (managed: see ~/.config/gamekeeper/profiles.toml [watch])\n"
               "__GL_SHADER_DISK_CACHE_SIZE=12000000000\n__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1\n# <<< gamekeeper\n")
        t = check.env_file_text(old)
        self.assertEqual(t.count(">>> gamekeeper"), 1)
        self.assertIn(check.BEGIN, t)

    def test_block(self):
        t = check.env_file_text("__GL_SHADER_DISK_CACHE_SIZE=12000000000\n")
        self.assertIn("__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1", t)
        self.assertEqual(t.count("__GL_SHADER_DISK_CACHE_SIZE"), 1)
        self.assertEqual(check.env_file_text(t), t)  # idempotent
        both = "__GL_SHADER_DISK_CACHE_SIZE=1\n__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1\n"
        self.assertEqual(check.env_file_text(both), both)  # user's own lines suffice


WUWA = """
[games.3513350]
name = "Wuthering Waves"
env = { PROTON_ENABLE_WAYLAND = "1" }
fps_log = true

[[games.3513350.rules]]
why = "heap"
if_gpu = "nvidia"
if_vkd3d_below = "3.2"
env = { VKD3D_CONFIG = "descriptor_heap" }
"""


class Options(unittest.TestCase):
    def tearDown(self):
        paths.SETTINGS.unlink(missing_ok=True)

    def test_defaults_suit_anyone_and_specific_things_are_opt_in(self):
        o = options.load()
        self.assertTrue(o["notify"] and o["cache_watch"] and o["driver_notice"])
        self.assertFalse(o["proton_autoupdate"] or o["nvidia_cache_env"] or o["fps_log"])

    def test_settings_win_key_by_key(self):
        paths.SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        paths.SETTINGS.write_text(json.dumps({"gamekeeper": {"proton_autoupdate": True, "bogus": 1,
                                                              "notify": "yes"}}))
        o = options.load()
        self.assertTrue(o["proton_autoupdate"])
        self.assertTrue(o["cache_watch"])           # (untouched keys keep their default)
        self.assertNotIn("bogus", o)
        self.assertIs(o["notify"], True)            # (only booleans count)

    def test_settings_reach_a_game_without_a_profile_value(self):
        paths.SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        paths.SETTINGS.write_text(json.dumps({"gamekeeper": {"performance": False, "fps_log": True}}))
        _, _, opts = profiles.plan({"games": {"1": {}}}, "1", {})
        self.assertFalse(opts["performance"])
        self.assertTrue(opts["fps_log"])


class Launch(unittest.TestCase):
    def test_prepare_never_needs_steam(self):
        tool = Path(TMP, "tool")
        (tool / "files/lib/wine/vkd3d-proton/x86_64-windows").mkdir(parents=True)
        (tool / "files/lib/wine/vkd3d-proton/x86_64-windows/d3d12core.dll").write_bytes(b"\x003.1.0\x00")
        (tool / "proton").write_text("#!/bin/sh\n")
        (tool / "version").write_text("1 dwproton-11.0-18\n")
        paths.PROFILES.parent.mkdir(parents=True, exist_ok=True)
        paths.PROFILES.write_text(profiles.DEFAULT_FILE.read_text() + WUWA)
        argv = ["/srt/_v2-entry-point", "--verb=waitforexitandrun", "--", str(tool / "proton"),
                "waitforexitandrun", "/g/Client.exe"]
        env, final, info = launch.prepare(argv, {"SteamAppId": "3513350", "PATH": os.environ["PATH"]})
        self.assertEqual(info["versions"]["vkd3d"], "3.1.0")
        self.assertEqual(env["PROTON_ENABLE_WAYLAND"], "1")
        self.assertEqual(final[-len(argv):], argv)
        if profiles.gpu_vendor() == "nvidia":
            self.assertEqual(env["VKD3D_CONFIG"], "descriptor_heap")
        self.assertEqual(env["MANGOHUD"], "1")



class ProtonSwap(unittest.TestCase):
    def setUp(self):
        import io
        import tarfile
        self.base = Path(os.environ["GK_STEAM_ROOT"]) / "compatibilitytools.d"
        old = self.base / "DW-Proton Latest"
        old.mkdir(parents=True, exist_ok=True)
        (old / "proton").write_text("old")
        (old / "version").write_text("1 dwproton-11.0-14\n")
        # a release tarball with one top directory, like dawn.wine's
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:xz") as tf:
            for name, data in (("dwproton-11.0-18-x86_64/proton", b"new"),
                               ("dwproton-11.0-18-x86_64/version", b"2 dwproton-11.0-18\n")):
                ti = tarfile.TarInfo(name)
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
            link = tarfile.TarInfo("dwproton-11.0-18-x86_64/z:")
            link.type, link.linkname = tarfile.SYMTYPE, "/"
            tf.addfile(link)
        self.blob = buf.getvalue()
        import hashlib
        self.sha = hashlib.sha512(self.blob).hexdigest()
        proton.latest_release = lambda spec=proton.DW: {
            "tag": "dwproton-11.0-18", "url": "https://x/dwproton-11.0-18-x86_64.tar.xz",
            "sha_url": "https://x/sha", "size": len(self.blob), "notes": "- fixed things", "date": ""}

        class R(io.BytesIO):
            def __enter__(s): return s
            def __exit__(s, *a): return False
        proton._get = lambda url, timeout=30: R(self.blob if url.endswith(".tar.xz")
                                                else f"{self.sha}  f\n".encode())
        steam.running_games = lambda: {}
        steam.processes_using = lambda p: []

    def test_update_then_rollback(self):
        st = {}
        r = proton.update(st)
        self.assertTrue(r["changed"], r)
        latest, prev = self.base / "DW-Proton Latest", self.base / "DW-Proton Previous"
        self.assertEqual((latest / "proton").read_text(), "new")
        self.assertEqual((prev / "proton").read_text(), "old")
        self.assertIn('"DW-Proton Previous"', (prev / "compatibilitytool.vdf").read_text())
        self.assertTrue((latest / "z:").is_symlink())
        self.assertFalse((self.base / ".gamekeeper-download").exists())
        self.assertEqual(proton.update(st)["why"], "up to date")
        bad, good = proton.rollback(st)
        self.assertEqual((bad, good), ("dwproton-11.0-18", "dwproton-11.0-14"))
        self.assertEqual((latest / "proton").read_text(), "old")
        self.assertIn("rolled back", proton.update(st)["why"])  # not re-installed

    def test_postponed_while_a_game_runs(self):
        steam.running_games = lambda: {"3513350": 1}
        r = proton.update({})
        self.assertFalse(r["changed"])
        self.assertIn("game is running", r["why"])

    def test_bad_checksum_keeps_old(self):
        self.sha = "0" * 128
        with self.assertRaises(RuntimeError):
            proton.update({})
        self.assertEqual((self.base / "DW-Proton Latest" / "proton").read_text(), "old")


if __name__ == "__main__":
    unittest.main()
