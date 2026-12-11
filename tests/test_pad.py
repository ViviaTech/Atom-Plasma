"""bin/pad.py (the game controller daemon): what it can check without a controller or a session. The keyboard
layouts the on-screen keyboard draws (libxkbcommon), the characters it can type as keys and the ones that go
through the clipboard, and which focused windows count as games. The daemon itself is tested live
(it drives the real pointer and keys): see its docstring."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("pad", ROOT / "bin/pad.py")
pad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pad)


class Layouts(unittest.TestCase):
    def test_us(self):
        k = pad.Keymap("us")
        rows = [[key["l"][0] for key in row] for row in k.rows()]
        self.assertEqual(rows[1][:10], list("qwertyuiop"))
        self.assertEqual(rows[2][:9], list("asdfghjkl"))
        self.assertFalse(k.has102)                          # (an ANSI keyboard: no key left of Z)
        self.assertEqual(rows[3][0], "z")
        self.assertEqual(k.chars["@"], (3, 1))              # Shift+2
        self.assertEqual(k.chars["A"], (30, 1))
        self.assertNotIn("é", k.chars)                      # (through the clipboard)

    def test_pt(self):
        k = pad.Keymap("pt")
        self.assertTrue(k.has102)                           # (ISO: < > left of Z)
        self.assertEqual(k.chars["ç"], (39, 0))
        self.assertEqual(k.chars["@"], (3, 2))              # AltGr+2
        acute = next(key for row in k.rows() for key in row if key["code"] == 27)
        self.assertTrue(acute["dead"][0])                   # ´ composes with the next letter
        self.assertNotIn("´", k.chars)                      # (a dead key never types itself)

    def test_json_is_what_the_keyboard_reads(self):
        j = pad.Keymap("us").json()
        self.assertEqual((j["layout"], len(j["rows"])), ("us", 4))
        self.assertTrue(all({"code", "l", "dead"} <= set(key) for row in j["rows"] for key in row))


class Games(unittest.TestCase):
    def test_by_window(self):
        self.assertTrue(pad.is_game({"cls": "steam_app_1172470"}))
        self.assertTrue(pad.is_game({"cls": "gamescope"}))
        self.assertTrue(pad.is_game({"cls": "steam", "caption": "Steam Big Picture Mode"}))
        self.assertFalse(pad.is_game({"cls": "steam", "caption": "Steam"}))
        self.assertFalse(pad.is_game({"cls": "zen", "full": True}))     # (a fullscreen video isn't a game)
        self.assertFalse(pad.is_game({}))

    def test_by_process(self):
        import os
        self.assertFalse(pad.is_game({"cls": "python3", "pid": os.getpid()}))   # (this process: no Steam, no Wine)
        self.assertFalse(pad.is_game({"cls": "x", "pid": 999999999}))           # (gone)


class Modes(unittest.TestCase):
    """pick() / flip(): the mode, and View + Menu held (a choice that belongs to the window in front)."""

    def test_automatic(self):
        self.assertEqual(pad.pick(game=True), "game")
        self.assertEqual(pad.pick(game=False), "desktop")
        self.assertEqual(pad.pick(game=False, osk=True), "osk")
        self.assertEqual(pad.pick(game=False, shell="launcher"), "shell")
        self.assertEqual(pad.pick(game=True, shell="launcher"), "game")     # (game mode reads nothing anyway)

    def test_chord_in_a_game_and_back(self):
        choice = pad.flip(game=True)
        self.assertEqual(choice, "desktop")                     # (a game's launcher: the pointer)
        self.assertEqual(pad.pick(game=True, choice=choice), "desktop")
        self.assertIsNone(pad.flip(game=True, choice=choice))   # (again: automatic, so game mode, not a hold)
        # the old bug: "back" held game mode for good, and the desktop after the game had a dead controller

    def test_chord_on_the_desktop(self):
        self.assertEqual(pad.flip(game=False), "game")          # (a game Atom doesn't know)
        self.assertIsNone(pad.flip(game=False, choice="game"))

    def test_another_window_starts_automatic(self):
        # (the launcher in desktop mode starts the game: the game's window has no choice, so it gets the controller)
        self.assertEqual(pad.pick(game=True, choice=None), "game")

    def test_under_a_hold_from_settings(self):
        self.assertEqual(pad.pick(game=True, hold="desktop"), "desktop")
        self.assertEqual(pad.flip(game=True, hold="desktop"), "game")
        self.assertIsNone(pad.flip(game=True, hold="desktop", choice="game"))
        self.assertEqual(pad.pick(game=False, hold="game"), "game")
        self.assertEqual(pad.flip(game=False, hold="game"), "desktop")

    def test_a_choice_wins_over_the_keyboard_and_the_shell(self):
        self.assertEqual(pad.pick(game=False, osk=True, choice="game"), "game")
        self.assertEqual(pad.pick(game=True, shell="power", choice="desktop"), "shell")


if __name__ == "__main__":
    unittest.main()
