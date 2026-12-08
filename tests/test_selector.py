"""The selector (the focus's highlight): Rice Selector's built-in styles run offscreen (tests/qml/selector.qml), and
atom/selectors.py finding the styles (built-in, yours) and choosing one.

Fade lands in place (the new ring fades in on its item, the old one fades out round its own, opening outward); Glide
travels; both stay glued to an item that moves (same item, same part) and fade out on hide(). A missing style falls
back to fade; a user's style can be a built-in one with its own timing (SelectorFade { outMs: 260 })."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
QML = ROOT / "tests" / "qml" / "selector.qml"


@unittest.skipUnless(shutil.which("qml6"), "needs qml6 (qt6-declarative)")
class Styles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as home:
            mine = Path(home) / ".config/atom-plasma/selectors/mine"
            mine.mkdir(parents=True)
            (mine / "Motion.qml").write_text("import Rice\nSelectorFade { outMs: 260 }\n")
            env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen", QT_FORCE_STDERR_LOGGING="1")
            out = subprocess.run(["qml6", "-I", str(ROOT / "qml"), str(QML)], env=env, capture_output=True, text=True,
                                 timeout=30)
        cls.log = out.stderr
        cls.got = {}
        for line in out.stderr.splitlines():
            if line.startswith("qml: sel "):
                what, data = line[len("qml: sel "):].split(" ", 1)
                cls.got[what] = json.loads(data)

    def at(self, what):
        self.assertIn(what, self.got, self.log)
        return self.got[what]

    def test_no_qml_errors(self):
        bad = [line for line in self.log.splitlines() if ("Error" in line or "error" in line) and "nope" not in line]
        self.assertEqual(bad, [])

    def test_styles_load(self):
        st = self.at("styles")
        self.assertEqual(st["nope"], "fade")                    # (missing: falls back)
        self.assertEqual((st["mine"], st["mineOut"], st["fadeOut"]), ("mine", 260, 170))

    def test_fade_lands_in_place(self):
        moving = self.at("fade-moving")
        self.assertTrue(moving["moving"])
        self.assertEqual((moving["cur"]["x"], moving["cur"]["o"]), (296, 0))     # at the new item, 4 px out, still clear
        self.assertEqual(moving["marks"][0]["o"], 1)                              # the old one still there
        moved = self.at("fade-moved")
        self.assertFalse(moved["moving"])
        self.assertEqual(moved["cur"], {"x": 300, "y": 20, "w": 120, "o": 1})
        self.assertEqual((moved["marks"][0]["x"], moved["marks"][0]["o"]), (2, 0))   # it opened 8 px round its item, gone

    def test_glide_travels(self):
        self.assertEqual(self.at("glide-moving")["cur"]["x"], 10)                 # (it sets off from where it was)
        self.assertEqual(self.at("glide-moved")["cur"], {"x": 300, "y": 20, "w": 120, "o": 1})

    def test_glued_to_a_moving_item(self):
        for s in ("fade", "glide"):
            self.assertEqual(self.at(s + "-follow")["cur"]["y"], 70, s)        # at once, no animation

    def test_hide(self):
        self.assertIsNone(self.at("fade-hidden")["cur"])
        self.assertTrue(all(m["o"] == 0 for m in self.at("fade-hidden")["marks"]))
        self.assertEqual(self.at("glide-hidden")["cur"]["o"], 0)


class Discovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        from atom import selectors, util
        self.sel, self.util = selectors, util
        self.user = home / "selectors"
        for k, v in (("USER_DIR", self.user),):
            p = mock.patch.object(selectors, k, v)
            p.start()
            self.addCleanup(p.stop)
        for k, v in (("SETTINGS", home / "settings.json"), ("ROOT", home)):
            p = mock.patch.object(util, k, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(util, "hold_lock", lambda *a, **k: None)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def mine(self, name, meta=None, motion=True):
        d = self.user / name
        d.mkdir(parents=True)
        if motion:
            (d / "Motion.qml").write_text("import Rice\nSelectorFade {}\n")
        if meta is not None:
            (d / "selector.json").write_text(json.dumps(meta))

    def test_builtins_first(self):
        self.mine("brackets", {"name": "Brackets", "description": "Corners only."})
        self.mine("fade", {"name": "Not the real fade"})            # (a built-in id: the built-in one wins)
        self.mine("no-motion", {"name": "Broken"}, motion=False)    # (no Motion.qml: not a style)
        self.mine("Bad_Name")
        got = [(s["id"], s["name"], s["builtin"]) for s in self.sel.discover()]
        self.assertEqual(got, [("fade", "Fade", True), ("glide", "Glide", True), ("brackets", "Brackets", False)])

    def test_choose(self):
        self.assertEqual(self.sel.current(), "fade")
        self.assertFalse(self.sel.choose("nope"))
        self.assertTrue(self.sel.choose("glide"))
        self.assertEqual(self.util.user_settings()["selector"], {"style": "glide"})
        self.assertEqual(self.sel.current(self.util.user_settings()), "glide")
        self.assertEqual(self.sel.current({"selector": {"style": "gone"}}), "fade")      # (removed: as the QML does)
        info = self.sel.info({"selector": {"style": "glide"}})
        self.assertEqual([s["id"] for s in info["styles"] if s["current"]], ["glide"])


if __name__ == "__main__":
    unittest.main()
