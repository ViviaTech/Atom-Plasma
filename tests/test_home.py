"""atom/home.py: the launcher's data (Steam's art per game, KActivities' usage per app)."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from atom import home


class HomeData(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        apps = self.tmp / "applications"
        apps.mkdir()
        (apps / "Yakuza 0.desktop").write_text("[Desktop Entry]\nName=Yakuza 0\nExec=steam steam://rungameid/638970\n")
        (apps / "org.kde.konsole.desktop").write_text("[Desktop Entry]\nName=Konsole\nExec=konsole\n")
        sub = apps / "kde"
        sub.mkdir()
        (sub / "game.desktop").write_text("[Desktop Entry]\nExec=steam steam://rungameid/42\n")
        cache = self.tmp / "librarycache"
        flat = cache / "638970"
        flat.mkdir(parents=True)
        for n in ("library_600x900.jpg", "library_hero.jpg", "logo.png", "header.jpg"):
            (flat / n).write_bytes(b"x")
        hashed = cache / "42" / "0a1b"
        hashed.mkdir(parents=True)
        (hashed / "library_capsule.jpg").write_bytes(b"x")
        (cache / "42" / "ff09").mkdir()
        (cache / "42" / "ff09" / "library_hero.jpg").write_bytes(b"x")
        db = self.tmp / "database"
        c = sqlite3.connect(db)
        c.execute("create table ResourceScoreCache (usedActivity, initiatingAgent, targettedResource, scoreType, cachedScore, firstUpdate, lastUpdate)")
        rows = [(":global", "a", "applications:org.kde.konsole.desktop", 0, 10.5, 1, 100),
                ("x", "b", "applications:org.kde.konsole.desktop", 0, 2.0, 1, 300),
                (":global", "a", "file:///home/x.txt", 0, 5, 1, 400)]
        c.executemany("insert into ResourceScoreCache values (?,?,?,?,?,?,?)", rows)
        c.commit()
        c.close()
        self.apps, self.cache, self.db = [apps], cache, db

    def test_games_and_their_art(self):
        d = home.build(self.apps, self.cache, self.db)
        y = d["games"]["Yakuza 0.desktop"]
        self.assertEqual(y["appid"], "638970")
        self.assertTrue(y["portrait"].endswith("library_600x900.jpg"))
        self.assertTrue(y["header"].endswith("header.jpg"))
        g = d["games"]["kde-game.desktop"]           # a subfolder's file: its id joins the path with '-'
        self.assertTrue(g["portrait"].endswith("library_capsule.jpg"))      # hashed subfolders, the older name
        self.assertTrue(g["hero"].endswith("library_hero.jpg"))
        self.assertNotIn("logo", g)
        self.assertNotIn("org.kde.konsole.desktop", d["games"])

    def test_grid_art_for_non_steam_games_and_custom_picks(self):
        appid = 3993613248                           # a non-Steam game: rungameid = appid << 32 | 0x02000000
        (self.apps[0] / "Port.desktop").write_text(
            f"[Desktop Entry]\nName=Port\nExec=steam steam://rungameid/{appid << 32 | 0x02000000}\n")
        grid = self.tmp / "userdata" / "300" / "config" / "grid"
        grid.mkdir(parents=True)
        for n in (f"{appid}.png", f"{appid}p.jpg", f"{appid}_hero.png", f"{appid}_logo.png", f"{appid}_icon.png",
                  "638970_hero.jpg"):
            (grid / n).write_bytes(b"x")
        d = home.build(self.apps, self.cache, self.db, userdata=self.tmp / "userdata")
        p = d["games"]["Port.desktop"]
        self.assertEqual(p["header"], str(grid / f"{appid}.png"))
        self.assertEqual(p["portrait"], str(grid / f"{appid}p.jpg"))
        self.assertEqual(p["hero"], str(grid / f"{appid}_hero.png"))
        self.assertEqual(p["logo"], str(grid / f"{appid}_logo.png"))
        y = d["games"]["Yakuza 0.desktop"]           # a store game: the custom hero wins, the cache fills the rest
        self.assertEqual(y["hero"], str(grid / "638970_hero.jpg"))
        self.assertTrue(y["header"].endswith("header.jpg"))
        self.assertEqual(home.grid_art(1, self.tmp / "nope"), {})

    def test_usage_adds_up_activities(self):
        u = home.build(self.apps, self.cache, self.db)["usage"]
        self.assertEqual(u["org.kde.konsole.desktop"], {"last": 300, "score": 12.5})
        self.assertEqual(len(u), 1)                  # files aren't apps

    def test_missing_sources_are_empty(self):
        d = home.build([], self.tmp / "nope", self.tmp / "nodb")
        self.assertEqual(d, {"games": {}, "usage": {}})


if __name__ == "__main__":
    unittest.main()


class SteamPlaytime(unittest.TestCase):
    def test_reads_playtime_and_last_played(self):
        import tempfile
        from atom import home
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "123" / "config"
            cfg.mkdir(parents=True)
            (cfg / "localconfig.vdf").write_text('''"UserLocalConfigStore"
{
	"Software" { "Valve" { "Steam" { "apps" {
		"2358720"
		{
			"LastPlayed"		"1791970303"
			"Playtime"		"3430"
		}
		"638970"
		{
			"Playtime"		"88"
		}
	} } } }
}
''')
            got = home.steam_playtime(Path(d))
        self.assertEqual(got["2358720"], {"played": 3430, "lastPlayed": 1791970303})
        self.assertEqual(got["638970"], {"played": 88})

    def test_no_steam(self):
        from atom import home
        self.assertEqual(home.steam_playtime(Path("/nonexistent/steam")), {})
