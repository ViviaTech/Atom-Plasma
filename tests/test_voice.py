"""modules/voice: the manifest, the launcher's choices, and the text between the model and the voice (stdlib only:
the audio parts need the module's own venv and are checked by hand)."""
import importlib.machinery
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VOICE = ROOT / "modules/voice"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(VOICE))

from atom import modules  # noqa: E402
import tempfile  # noqa: E402

from atomvoice import lexicon, norm, text  # noqa: E402

loader = importlib.machinery.SourceFileLoader("atom_voice_cli", str(VOICE / "bin/atom-voice"))
spec = importlib.util.spec_from_loader("atom_voice_cli", loader)
cli = importlib.util.module_from_spec(spec)
loader.exec_module(cli)


class Manifest(unittest.TestCase):
    def test_discovered_off_by_default(self):
        mod = modules.get("voice")
        self.assertIsNotNone(mod)
        self.assertIs(mod["default_enabled"], False)          # it listens to a mic and needs an API key: opt in
        self.assertEqual(mod["systemd"], ["atom-plasma-voice.service"])
        self.assertTrue(any(p.endswith("atom-plasma-voice.service") for p in mod["systemd_paths"]))

    def test_theme_page_options_are_renderable(self):
        # The Theme page draws bool and choice options; the rest are for `rice.py modules set` only
        mod = modules.get("voice")
        shown = [o for o in mod["schema"] if o["type"] in ("bool", "choice")]
        self.assertGreaterEqual(len(shown), 8)
        for o in mod["schema"]:
            if o["type"] == "choice":
                self.assertIn(o["default"], [x["value"] for x in o["options"]], o["key"])

    def test_models_are_pinned(self):
        spec = json.loads((VOICE / "models.json").read_text())
        for name in ("wake", "vad", "turn", "stt", "kokoro", "supertonic"):
            self.assertRegex(spec[name]["sha256"], r"^[0-9a-f]{64}$", name)
            self.assertTrue(spec[name]["url"].startswith("https://"), name)
            self.assertNotIn("/main/", spec[name]["url"], name)          # a fixed revision, not a branch

    def test_requirements_pinned(self):
        for line in (VOICE / "requirements.txt").read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                self.assertRegex(line, r"^[a-z0-9_-]+==[0-9.]+$")


class Launcher(unittest.TestCase):
    def test_tts_model_follows_language(self):
        self.assertEqual(cli.tts_model({"voice": "kokoro:bm_george", "language": "en"}), "kokoro")
        self.assertEqual(cli.tts_model({"voice": "kokoro:bm_george", "language": "pt"}), "supertonic")
        self.assertEqual(cli.tts_model({"voice": "supertonic:5", "language": "en"}), "supertonic")
        self.assertEqual(cli.needed_models({"voice": "kokoro:af_heart", "language": "en"}),
                         ["wake", "vad", "turn", "stt", "kokoro"])

    def test_unit_runs_the_launcher(self):
        unit = (VOICE / "systemd/atom-plasma-voice.service").read_text()
        self.assertIn("modules/voice/bin/atom-voice run", unit)
        self.assertIn("%h/.local/bin", unit)                  # where `claude` lives, for the jobs


class Speech(unittest.TestCase):
    def test_sentences_come_out_as_they_end(self):
        s = text.Splitter()
        out = s.feed("Sure. The shell crashed a minute ago")
        self.assertEqual(out, ["Sure."])
        out = s.feed(", so I restarted it. Everything looks fine")
        self.assertEqual(out, ["The shell crashed a minute ago, so I restarted it."])
        self.assertEqual(s.flush(), ["Everything looks fine"])

    def test_first_piece_may_break_at_a_comma(self):
        s = text.Splitter()
        out = s.feed("Your GPU is at sixty one degrees and barely working, ")
        self.assertEqual(out, ["Your GPU is at sixty one degrees and barely working,"])

    def test_markdown_never_reaches_the_voice(self):
        self.assertEqual(text.speakable("**Done.** See `~/.config/x` or https://example.com"),
                         "Done. See /.config/x or a link")
        self.assertEqual(text.speakable("It takes ~5 minutes, job #3"), "It takes ~5 minutes, job #3")
        self.assertEqual(text.speakable("- first\n- second"), "first second")
        self.assertEqual(text.speakable("```\nrm -rf /\n```\nok"), "ok")

    def test_yes_and_no(self):
        for yes in ("yes", "Yeah, go ahead.", "sure", "do it", "okay", "Sim, pode.", "Sí, dale"):
            self.assertTrue(text.is_yes(yes), yes)
        for no in ("no", "nope", "yes, wait, no", "don't", "hmm", "", "what?", "não", "maybe later"):
            self.assertFalse(text.is_yes(no), no)

    def test_wake_phrase_stripped(self):
        self.assertEqual(text.strip_wake("Hey Jarvis, what's the GPU temperature?"), "what's the GPU temperature?")
        self.assertEqual(text.strip_wake("Jarvis"), "")
        self.assertEqual(text.strip_wake("hey jarvis"), "")
        self.assertEqual(text.strip_wake("Restart the shell"), "Restart the shell")
        self.assertEqual(text.strip_wake("Hey Friday, play music", name="Friday"), "play music")



class WakeCut(unittest.TestCase):
    """After a wake, the words spoken before it fired are the wake phrase (the recognizer's token times say which);
    a name-like word timed just after it goes too."""

    TOKENS = [" He", "y", " Ja", "r", "vi", "s", ",", " ", "act", "i", "va", "te", " the", " T", "V", " fo", "cu", "s"]
    TIMES = [0.96, 0.96, 1.36, 1.44, 1.52, 1.60, 1.68, 1.76, 1.76, 1.84, 1.92, 2.00, 2.08, 2.16, 2.32, 2.56, 2.64, 2.72]

    def test_words_before_the_wake_are_dropped(self):
        self.assertEqual(text.words_after(self.TOKENS, self.TIMES, 1.7), "activate the TV focus")
        self.assertEqual(text.words_after(self.TOKENS, self.TIMES, 0.0), "Hey Jarvis, activate the TV focus")

    def test_a_late_wake_word_goes_too(self):
        tokens = [" A", " Jar", "vis", " run", " c", "ustom", " command"]
        times = [0.98, 1.04, 1.12, 1.6, 1.92, 2.0, 2.24]
        self.assertEqual(text.words_after(tokens, times, 0.94), "run custom command")
        self.assertEqual(text.words_after([" Paris", " weather"], [2.0, 2.3], 0.94), "Paris weather")  # (later)
        for w in ("Hearvis", "Javiers", "Arvis", "hey"):
            self.assertTrue(text.wakeish(w), w)
        for w in ("activate", "run", "mute", "what"):
            self.assertFalse(text.wakeish(w), w)


class Subagents(unittest.TestCase):
    """Lookups and running one command are always Haiku at medium effort; real jobs run the model asked for."""

    def setUp(self):
        from atomvoice import jobs, tools
        self.jobs, self.tools = jobs, tools

    def cmd(self, **job):
        base = {"title": "run command 477", "task": "find and run 477", "size": "quick", "act": True,
                "model": "opus", "effort": "max"}
        cmd = self.jobs.command("claude", base | job)
        flag = lambda f: cmd[cmd.index(f) + 1] if f in cmd else None  # noqa: E731
        return cmd, flag

    def test_quick_is_always_haiku_medium(self):
        cmd, flag = self.cmd()
        self.assertEqual((flag("--model"), flag("--effort"), flag("--permission-mode")), ("haiku", "medium", "auto"))
        self.assertIn("~/.local/bin", flag("--append-system-prompt"))           # (where a lookup looks first)
        self.assertEqual(self.cmd(act=False)[1]("--permission-mode"), "plan")

    def test_jobs_run_the_model_asked_for(self):
        _, flag = self.cmd(size="job", model="opus", effort="high")
        self.assertEqual((flag("--model"), flag("--effort")), ("opus", "high"))
        _, flag = self.cmd(size="job", model="fable", effort="auto")
        self.assertEqual((flag("--model"), flag("--effort")), ("fable", None))  # (auto: Claude Code decides)
        self.assertEqual(self.cmd(size="job", model="gpt")[1]("--model"), "sonnet")
        self.assertNotIn("~/.local/bin", self.cmd(size="job")[1]("--append-system-prompt"))

    def test_job_lifecycle(self):
        """A job from start to its spoken outcome, with a stand-in `claude` (the agent's state file lists jobs)."""
        import threading
        from unittest import mock
        from atomvoice import config
        with tempfile.TemporaryDirectory() as d:
            out, fake = Path(d) / "out.json", Path(d) / "claude"
            out.write_text(json.dumps({"result": "Found it.\nSPOKEN: 477 executed.", "session_id": "s1",
                                       "is_error": False}))
            fake.write_text(f"#!/bin/sh\nsleep 0.3\ncat '{out}'\n")
            fake.chmod(0o755)
            done = threading.Event()
            with mock.patch.object(config, "STATE", Path(d)), mock.patch.object(self.jobs.shutil, "which",
                                                                                 return_value=str(fake)):
                js = self.jobs.Jobs(lambda job: done.set())
                job = js.start("run command 477", "find and run 477", size="quick", act=True, model="opus")
                self.assertEqual(js.summary(), [{"id": "1", "title": "run command 477", "size": "quick",
                                                 "model": "haiku", "act": True, "status": "running"}])
                self.assertTrue(done.wait(10))
            self.assertEqual((job["status"], job["spoken"], job["session"]), ("done", "477 executed.", "s1"))
            self.assertEqual(js.summary()[0]["status"], "done")
            self.assertIn("quick haiku, act", js.listing())
            self.assertEqual(len(list((Path(d) / "jobs").glob("1-*.json"))), 1)

    def test_tool_schemas(self):
        defs = {t["name"]: t for t in self.tools.definitions(False)}
        delegate = defs["delegate"]["input_schema"]
        self.assertEqual(set(delegate["required"]), {"title", "task", "size", "act", "model", "effort", "user_asked"})
        self.assertEqual(delegate["properties"]["model"]["enum"], ["haiku", "sonnet", "opus", "fable"])
        self.assertIn("user_asked", defs["desktop_action"]["input_schema"]["required"])
        self.assertEqual(self.tools.question(self.tools.ACTIONS["restart_shell"][0]),
                         "Shall I restart the desktop shell?")


class Numbers(unittest.TestCase):
    """Kokoro's lexicon has no digits and Supertonic garbles them in Portuguese: every number becomes words."""

    def test_english(self):
        n = lambda t: norm.normalize(t, "en")  # noqa: E731
        self.assertEqual(n("Your GPU is at 61°C, fan at 45%."),
                         "Your GPU is at sixty one degrees, fan at forty five percent.")
        self.assertEqual(n("It took 2.5 GB at 14:30, ~5-10 minutes."),
                         "It took two point five gigabytes at fourteen thirty, about five to ten minutes.")
        self.assertEqual(n("RTX 4060 at 2560x1440, in 2026, 1,234 files"),
                         "RTX forty sixty at twenty five sixty by fourteen forty, in twenty twenty six, "
                         "one thousand two hundred and thirty four files")
        self.assertEqual(n("Plasma 6.8.1 costs €12.50, job #3, -5°, 1 GB, 22nd"),
                         "Plasma six point eight point one costs twelve euros fifty, job number three, minus five "
                         "degrees, one gigabyte, twenty second")
        self.assertEqual(n("on 2026-12-05 at 9:05"), "on December fifth, twenty twenty six at nine oh five")

    def test_portuguese_and_spanish(self):
        self.assertEqual(norm.normalize("A placa está a 61 graus, 45%, 2,5 GB, custou 1.234,50 € às 14:30.", "pt"),
                         "A placa está a sessenta e um graus, quarenta e cinco por cento, dois vírgula cinco "
                         "gigabytes, custou mil duzentos e trinta e quatro euros e cinquenta às catorze e trinta.")
        self.assertEqual(norm.normalize("101 itens, 1100, 2000000, 2026", "pt"),
                         "cento e um itens, mil e cem, dois milhões, dois mil e vinte e seis")
        self.assertEqual(norm.normalize("Hace 21°C, cuesta 1 € y 31 GB, 125 euros", "es"),
                         "Hace veintiún grados, cuesta un euro y treinta y un gigabytes, ciento veinticinco euros")


class Pronunciation(unittest.TestCase):
    """Kokoro skips words its lexicon lacks; lexicon.py builds them from words it has."""

    LEX = {"jar": "ʤ ˈ ɑ ː", "git": "ɡ ˈ ɪ t", "hub": "h ˈ ʌ b", "app": "ˈ a p", "what": "w ˌ ɒ t",
           "that": "ð ˈ a t", "box": "b ˈ ɒ k s", "update": "ˈ ʌ p d A t", "see": "s ˈ i ː", "the": "ð ə",
           "g": "ʤ ˈ i ː", "p": "p ˈ i ː", "u": "j ˈ u ː"}

    def make(self, d):
        main = Path(d) / "lex.txt"
        main.write_text("".join(f"{w} {ph}\n" for w, ph in self.LEX.items()))
        return lexicon.Lexicon(main, Path(d) / "extra.txt")

    def test_missing_words_are_built(self):
        with tempfile.TemporaryDirectory() as d:
            lx = self.make(d)
            self.assertEqual(lx.compose("apps")[0], "ˈ a p s")
            self.assertEqual(lx.compose("boxes")[0], "b ˈ ɒ k s ɪ z")
            self.assertEqual(lx.compose("what's"), ("w ˌ ɒ t s", "what is"))
            self.assertEqual(lx.compose("that'll")[0], "ð ˈ a t ᵊ l")
            self.assertEqual(lx.compose("updated")[0], "ˈ ʌ p d A t ɪ d")
            self.assertEqual(lx.compose("GPU"), ("ʤ ˌ i ː p ˌ i ː j ˈ u ː", "G P U"))
            self.assertEqual(lx.compose("github"), ("ɡ ˈ ɪ t h ˌ ʌ b", None))       # (a name: git + hub)
            self.assertEqual(lx.compose("githubs")[0], "ɡ ˈ ɪ t h ˌ ʌ b z")
            self.assertTrue(lx.compose("vivia")[0].startswith("v ˈ ɪ"))          # (a guess, never silence)

    def test_names_are_written_before_the_voice_loads(self):
        with tempfile.TemporaryDirectory() as d:
            lx = self.make(d)
            lx.write_names()
            self.assertIn("jarvis ʤ ˈ ɑ ː v ɪ s", (Path(d) / "extra.txt").read_text().splitlines())
            self.assertIn("jarvis", lx.loaded)

    def test_new_words_are_saved_once(self):
        with tempfile.TemporaryDirectory() as d:
            lx = self.make(d)
            self.assertEqual(lx.prepare("What's the GPU, apps?"), "what is the G P U, app?")
            self.assertTrue(lx.save())
            self.assertFalse(lx.save())
            lx.reloaded()
            self.assertEqual(lx.prepare("What's the GPU, apps?"), "What's the GPU, apps?")
            saved = (Path(d) / "extra.txt").read_text().splitlines()
            self.assertEqual(sorted(saved), ["apps ˈ a p s", "gpu ʤ ˌ i ː p ˌ i ː j ˈ u ː", "what's w ˌ ɒ t s"])


if __name__ == "__main__":
    unittest.main()
