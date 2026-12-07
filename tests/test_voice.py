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
        for name in ("wake", "oww_mel", "oww_emb", "vad", "turn", "stt", "kokoro", "supertonic"):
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


# a stand-in for `claude -p` in stream-json mode, scripted by what the user says
FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, sys, time
def out(o):
    o.setdefault("parent_tool_use_id", None)
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
def text(t):
    for part in (t[:3], t[3:]):
        out({"type": "stream_event", "event": {"type": "content_block_delta",
                                               "delta": {"type": "text_delta", "text": part}}})
    out({"type": "stream_event", "event": {"type": "content_block_stop"}})
def result():
    out({"type": "result", "subtype": "success", "is_error": False, "duration_ms": 5, "usage": {}})
def tool_call(name, args):
    out({"type": "control_request", "request_id": "r1", "request": {"subtype": "mcp_message", "server_name": "jarvis",
         "message": {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": args}}}})
    while True:
        m = json.loads(sys.stdin.readline())
        if m["type"] == "control_response":
            return m["response"]["response"]["mcp_response"]["result"]
while True:
    line = sys.stdin.readline()
    if not line:
        break
    m = json.loads(line)
    if m["type"] != "user":
        continue
    said = m["message"]["content"]
    out({"type": "system", "subtype": "init"})
    out({"type": "user", "message": {"role": "user", "content": said}})
    if "capital" in said:
        text("Canberra.")
    elif "477" in said:
        out({"type": "stream_event", "event": {"type": "content_block_start",
                                               "content_block": {"type": "tool_use", "name": "Agent"}}})
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Agent",
                                                           "input": {"run_in_background": True, "model": "haiku"}}]}})
        out({"type": "system", "subtype": "task_started", "task_id": "t1"})
        text("It's searching in the background now.")        # (filler: never spoken)
        result()
        time.sleep(0.4)
        out({"type": "assistant", "parent_tool_use_id": "x", "message": {"content": [{"type": "text", "text": "sub"}]}})
        out({"type": "system", "subtype": "task_notification", "task_id": "t1"})
        out({"type": "system", "subtype": "init"})
        text("Couldn't find command 477.")
    elif "bye" in said:
        r = tool_call("end_conversation", {})
        text("Sure." if not r.get("isError") else "Tool failed.")
    elif "crackling" in said:
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {
            "command": "t3 thread start ~/.t3/scratch - --wait --json", "run_in_background": True}}]}})
        out({"type": "system", "subtype": "task_started", "task_id": "t2"})
        text("I've started a thread in T3 Code.")             # (filler: never spoken)
    elif "goodnight" in said:
        text("Night.")
        out({"type": "assistant", "message": {"content": [{"type": "tool_use",
                                                           "name": "mcp__jarvis__end_conversation", "input": {}}]}})
        tool_call("end_conversation", {})
        text("Goodnight, sleep well.")                       # (said once already: never spoken)
    result()
'''


class ClaudeCodeBrain(unittest.TestCase):
    """The brain as a Claude Code session: its command line, and whole turns against a scripted stand-in."""

    def setUp(self):
        import queue
        import threading
        from unittest import mock
        from atomvoice import claude_code, config
        self.cc, self.queue, self.threading = claude_code, queue, threading
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        fake = d / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        for p in (mock.patch.object(config, "CONF", d), mock.patch.object(claude_code, "claude_path",
                                                                          return_value=str(fake))):
            p.start()
            self.addCleanup(p.stop)

        class Mouth:
            spoken = []

        class Agent:
            cfg = config.load() | {"name": "Jarvis", "language": "en", "brain": "haiku", "web_search": True,
                                   "confirm": True}
            want_end = False
            inbox = queue.Queue()
            mouth = Mouth()

            def speak(self, text, cancel):
                self.mouth.spoken.append(text)

            def timer(self, seconds, label):
                pass
        self.agent = Agent()
        self.brain = claude_code.CodeBrain(self.agent)
        self.addCleanup(self.brain.close)
        self.addCleanup(self.dir.cleanup)

    def flag(self, cmd, f):
        return cmd[cmd.index(f) + 1]

    def test_command(self):
        cmd = self.brain.command()
        self.assertEqual((self.flag(cmd, "--model"), self.flag(cmd, "--effort"), self.flag(cmd, "--permission-mode"),
                          self.flag(cmd, "--permission-prompts")), ("haiku", "medium", "auto", "none"))
        self.assertEqual(json.loads(self.flag(cmd, "--mcp-config"))["mcpServers"]["jarvis"],
                         {"type": "sdk", "name": "jarvis", "alwaysLoad": True})
        self.assertEqual(self.flag(cmd, "--allowedTools"), "mcp__jarvis__*")
        rules = self.flag(cmd, "--append-system-prompt")
        self.assertIn("you are Jarvis", rules)
        self.assertIn("When you can't tell, English.", rules)
        self.assertNotIn("{name}", rules)
        self.assertNotIn("<!--", rules)                       # (persona.md's comment for the user)
        names = {t["name"] for t in self.cc.tool_list()}
        self.assertEqual(names, {"check_system", "desktop_action", "look_at_screen", "window_control",
                                 "open_app_or_url", "youtube_search", "desktop_input", "device_control",
                                 "set_timer", "remember", "end_conversation"})
        # Default brain (when unset) is Sonnet, not Haiku
        self.agent.cfg = {k: v for k, v in self.agent.cfg.items() if k != "brain"}
        self.assertEqual(self.flag(self.brain.command(), "--model"), "sonnet")

    def test_t3_jobs(self):
        """With T3 Code, jobs become T3 threads (rules, and permission to run `t3 thread`); without it, subagents."""
        from unittest import mock
        with mock.patch.object(self.cc, "t3_command", return_value="/opt/t3/bin/t3"):
            cmd = self.brain.command()
            rules = self.flag(cmd, "--append-system-prompt")
            self.assertIn("/opt/t3/bin/t3 thread start", rules)
            self.assertIn("claude-sonnet", rules)
            self.assertIn("Bash(/opt/t3/bin/t3 thread:*)", cmd)
            self.assertNotIn("{t3", rules)
            self.agent.cfg = self.agent.cfg | {"t3_jobs": False}
            off = self.brain.command()
        self.agent.cfg = self.agent.cfg | {"t3_jobs": True}
        with mock.patch.object(self.cc, "t3_command", return_value=None):
            missing = self.brain.command()
        for cmd in (off, missing):
            rules = self.flag(cmd, "--append-system-prompt")
            self.assertNotIn("thread start", rules)
            self.assertIn("a background subagent with that model", rules)
            self.assertNotIn("<!--", rules)
            self.assertFalse(any(a.startswith("Bash(") for a in cmd))

    def test_t3_job_started(self):
        """Starting a T3 Code thread in the background: "On it.", and nothing else that turn."""
        self.brain.respond("Fix the crackling, use Opus.", self.threading.Event())
        self.assertEqual(self.agent.mouth.spoken, ["On it."])
        self.assertTrue(self.brain.working())

    def test_answer(self):
        out = self.brain.respond("What's the capital of Australia?", self.threading.Event())
        self.assertEqual((self.agent.mouth.spoken, out["end"]), (["Canberra."], False))

    def test_background_subagent(self):
        """"One moment." when the subagent starts, its filler unsaid, and the outcome when Claude Code speaks up."""
        self.brain.respond("Run custom command 477.", self.threading.Event())
        self.assertEqual(self.agent.mouth.spoken, ["One moment."])
        self.assertEqual(self.agent.inbox.get(timeout=10), ("brain",))
        started = []
        out = self.brain.background_turn(self.threading.Event(), lambda: started.append(1))
        self.assertEqual((out["spoke"], started), (True, [1]))
        self.assertEqual(self.agent.mouth.spoken[-1], "Couldn't find command 477.")
        self.assertFalse(self.brain.working())

    def test_voice_tools(self):
        out = self.brain.respond("Thanks, bye.", self.threading.Event())
        self.assertEqual((self.agent.mouth.spoken, out["end"]), (["Sure."], True))
        bad = self.brain._tool("desktop_action", {"action": "pause media", "user_asked": True})
        self.assertTrue(bad["isError"])
        self.assertIn("media_play_pause", bad["content"][0]["text"])
        ask = self.brain._tool("desktop_action", {"action": "restart_shell", "user_asked": False})
        self.assertIn("Shall I restart the desktop shell?", ask["content"][0]["text"])

    def test_nothing_after_ending(self):
        """Once it has spoken and ended the conversation, a second goodbye in the same turn stays unsaid."""
        out = self.brain.respond("That's me, goodnight.", self.threading.Event())
        self.assertEqual((self.agent.mouth.spoken, out["end"]), (["Night."], True))


class WakeName(unittest.TestCase):
    """Any name but Jarvis wakes it on its own through the keyword spotter: its spellings, word pieces, and the
    name cut from the transcript however the recognizer wrote it."""

    def test_name_cut_with_or_without_hey(self):
        for said in ("Neutrino, what time is it?", "Hey Neutrino what time is it?", "Okay, Neutrino, what time is it?",
                     "New Trino, what time is it?", "Neutrina, what time is it?"):
            self.assertEqual(text.strip_wake(said, "Neutrino"), "what time is it?", said)
        self.assertEqual(text.strip_wake("Neutrino", "Neutrino"), "")
        for kept in ("Nutrition facts, please.", "New tab please.", "Open the browser."):
            self.assertEqual(text.strip_wake(kept, "Neutrino"), kept)

    def test_pronunciations(self):
        lex = {"NEUTRINO": "N UW0 T R IY1 N OW0", "SKY": "S K AY1", "NET": "N EH1 T", "MISTER": "M IH1 S T ER0",
               "ROBOT": "R OW1 B AA2 T", "A": "EY1", "B": "B IY1"}
        lines = text.keyword_lines("Neutrino", lex)
        self.assertEqual(lines[0], "N UW0 T R IY1 N OW0 @NEUTRINO")
        self.assertIn("N UW1 T R IY1 N OW0 @NEUTRINO", lines)          # (leaned on)
        self.assertIn("N Y UW0 T R IY1 N OW0 @NEUTRINO", lines)        # (British "nyoo")
        self.assertEqual(text.pronounce("skynet", lex), "S K AY1 N EH1 T")   # (built from words it's made of)
        self.assertIsNone(text.pronounce("ab", lex))                     # (never from single letters)
        self.assertEqual(text.keyword_lines("Mister Robot", lex)[0], "M IH1 S T ER0 R OW1 B AA2 T @MISTER_ROBOT")
        self.assertEqual(text.keyword_lines("Zxq", lex), [])
        self.assertLessEqual(len(text.keyword_lines("Neutrino Neutrino Neutrino", lex)), 8 + 3)  # (+ its readings)

    def test_spanish_and_portuguese_ways_to_say_it(self):
        """The spotter's phones are English: the name's Spanish and Portuguese readings are added as its English
        ear hears them (measured: "neu" = OW, a tapped r after t = D or a dental TH R, the first syllable leaned),
        after the English lines, which stay as they were."""
        lex = {"NEUTRINO": "N UW0 T R IY1 N OW0"}
        self.assertEqual(text.spelled_readings("Neutrino", "es"),
                         ["N OW1 D IY1 N OW0", "N OW1 TH R IY1 N OW0", "N OW1 T R IY1 N OW0"])
        lines = text.keyword_lines("Neutrino", lex)
        self.assertEqual(lines[:4], ["N UW0 T R IY1 N OW0 @NEUTRINO", "N UW1 T R IY1 N OW0 @NEUTRINO",
                                     "N Y UW0 T R IY1 N OW0 @NEUTRINO", "N Y UW1 T R IY1 N OW0 @NEUTRINO"])
        self.assertIn("N AH0 T R IY1 N OW0 @NEUTRINO", lines)          # (run on after "Olá": n'trino)
        for spanish in ("N OW1 D IY1 N OW0", "N OW1 TH R IY1 N OW0", "N OW1 T R IY1 N OW0"):
            self.assertIn(f"{spanish} @NEUTRINO", lines)
        self.assertEqual(len(lines), len(set(lines)))                   # (Portuguese says it alike: no repeats)
        # spelling rules: stress by accent or ending, digraphs, Portuguese nasals and sibilants
        self.assertEqual(text.spelled_readings("Ramón", "es")[0], "R AA1 M OW1 N")
        self.assertEqual(text.spelled_readings("Clara", "es")[:2], ["K L AA1 D AA0", "K L AA1 R AA0"])
        self.assertEqual(text.spelled_readings("Guillermo", "es")[0], "G IY1 Y EH1 R M OW0")
        self.assertEqual(text.spelled_readings("Quique", "es"), ["K IY1 K EH0"])
        self.assertEqual(text.spelled_readings("João", "pt"), ["ZH OW1 AW1 N"])
        self.assertEqual(text.spelled_readings("Luísa", "pt"), ["L W IY1 Z AH0"])
        self.assertEqual(text.spelled_readings("Zxq", "es"), [])
        # a name the English dictionary lacks still gets its spoken readings, labelled without accents
        self.assertEqual(text.keyword_lines("Ramón", {}), ["R AA1 M OW1 N @RAMON", "R AH1 M AO1 N @RAMON"])

    def test_spanish_and_portuguese_greetings_and_spellings(self):
        for said, rest in (("Oye Neutrino, pon música.", "pon música."),
                           ("Hola Nutrino qué hora es", "qué hora es"),
                           ("O la neutrino, ¿qué tiempo hace hoy", "¿qué tiempo hace hoy"),   # (Hola as two words)
                           ("O i neutrino por música", "por música"),
                           ("Neutríno, ¿qué hora es?", "¿qué hora es?"),
                           ("Ó Neutrino, como está o tempo?", "como está o tempo?"),
                           ("Olá Netrino, abre o navegador.", "abre o navegador.")):
            self.assertEqual(text.strip_wake(said, "Neutrino"), rest, said)
        for kept in ("Oye, pon música.", "Hola, ¿qué tal?", "O nosso treino começa às oito.",
                     "Nosotros no tiramos nada."):
            self.assertEqual(text.strip_wake(kept, "Neutrino"), kept)
        self.assertEqual(text.strip_wake("Oye Jarvis, pon música"), "pon música")
        self.assertEqual(text.strip_wake("Ramon, qué hora es", "Ramón"), "qué hora es")
        # the spotter woke it late: the cut goes after the name, however it was spelled
        tokens = [" Ho", "la", " Neu", "trí", "no", ",", " qué", " ho", "ra", " es"]
        times = [0.2, 0.3, 0.5, 0.6, 0.7, 0.8, 1.0, 1.1, 1.2, 1.3]
        self.assertEqual(text.words_after(tokens, times, 1.4, "Neutrino", named=True), "qué hora es")

    def test_launcher_fetches_the_spotter_only_for_other_names(self):
        self.assertNotIn("kws", cli.needed_models({"name": "Jarvis", "voice": "supertonic:5"}))
        other = cli.needed_models({"name": "Neutrino", "voice": "supertonic:5"})
        self.assertIn("kws", other)
        self.assertIn("oww_mel", other)
        self.assertIn("oww_emb", other)
        spec = json.loads((VOICE / "models.json").read_text())["kws"]
        self.assertEqual(len(spec["sha256"]), 64)


class WakeVariants(unittest.TestCase):
    """name_span: phonetic en/es/pt matching + small Neutrino variants table, shared by strip_wake and words_after."""

    def test_name_span_positives_per_language(self):
        cases = (
            # English
            ("Neutrino, open YouTube", (0, 1)),
            ("Hey New Trino", (1, 3)),
            ("Hey New Trino, open YouTube", (1, 3)),
            ("Noo trino, pause the music", (0, 2)),
            ("New tree no, check weather", (0, 3)),
            ("Hey new tree know, open it", (1, 4)),
            ("Knew trino, stop", (0, 2)),
            ("Now trino, help me", (0, 2)),
            # Spanish
            ("Neutrino, puedes abrir YouTube", (0, 1)),
            ("Hola Nutrino, qué hora es", (1, 2)),
            ("Oye Neutrinito, pon música", (1, 2)),
            ("Hola Neotrino, abre el navegador", (1, 2)),
            ("Oye no treno, qué tiempo hace", (1, 3)),
            ("Hola no drino, para", (1, 3)),
            # Portuguese
            ("Han o trino, can you please ano YouTube", (0, 3)),
            ("Olá Netrino, abre o navegador.", (1, 2)),
            ("Ó Neutrinu, como está o tempo?", (1, 2)),
            ("Oi Neutrininho, liga a luz", (1, 2)),
            ("Neutrinho, abre o YouTube", (0, 1)),
            ("Não trino, abre o navegador", (0, 2)),
            ("On the trino, abre o YouTube", (0, 3)),
            # Overlap and earliest-match rules
            ("Neutrino, o tempo hoje", (0, 1)),
            ("Neutrino, what is a neutrino?", (0, 1)),
            # Consciously accepted ES/PT near-homophone (STT outputs "No trino" for Neutrino)
            ("No trino, open YouTube", (0, 2)),
        )
        for transcript, expected in cases:
            self.assertEqual(text.name_span(transcript, "Neutrino"), expected, transcript)

    def test_name_span_any_name_and_jarvis(self):
        for transcript, name, expected in (
            ("Hey Jarvis, status", "Jarvis", (1, 2)),
            ("J.A.R.V.I.S., status", "Jarvis", (0, 1)),
            ("Hey Travis, play music", "Jarvis", (1, 2)),
            ("Service, restart the shell", "Jarvis", (0, 1)),
            ("Hearvis, stop", "Jarvis", (0, 1)),
            ("Jarbis, stop", "Jarvis", (0, 1)),
            ("Jarvisito, stop", "Jarvis", (0, 1)),
            ("Hey Klara, lights off", "Clara", (1, 2)),
            ("Clarinha, abre a janela", "Clara", (0, 1)),
            ("Oye Clarita, pon música", "Clara", (1, 2)),
            ("Ramoncito, qué hora es", "Ramón", (0, 1)),
            ("Ramonzinho, que horas são", "Ramón", (0, 1)),
            ("Hey Fri day, play music", "Friday", (1, 3)),
            ("Sofia, what time is it", "Sophia", (0, 1)),
            ("Oye Kike, para", "Quique", (1, 2)),
            ("Hey Miss ter Robot, status", "Mister Robot", (1, 4)),
        ):
            self.assertEqual(text.name_span(transcript, name), expected, f"{transcript!r} ({name})")

    def test_name_span_negatives(self):
        for transcript in (
            "Nutrition facts, please.",
            "New tab please.",
            "Open the browser.",
            "neutral",
            "Newton",
            "No, Dino, I don't think so",
            "Nosotros no tiramos nada.",
            "O nosso treino começa às oito.",
            "No treino de hoje corri muito.",
            "O neutro fica no meio.",
            "What is a neutron star?",
            "A new train is arriving soon.",
            "A new tree in the park.",
            "La nutrición es muy importante.",
            "A nutrição é muito importante.",
            "Όριο τρίγ",
            "",
            "   ",
        ):
            self.assertIsNone(text.name_span(transcript, "Neutrino"), transcript)

    def test_strip_wake_and_words_after_real_transcripts(self):
        self.assertEqual(text.strip_wake("Han o trino, can you please ano YouTube", "Neutrino"),
                         "can you please ano YouTube")
        self.assertEqual(text.strip_wake("Hey New Trino", "Neutrino"), "")
        self.assertEqual(text.strip_wake("Hey New Trino, open YouTube", "Neutrino"), "open YouTube")
        self.assertEqual(text.strip_wake("Neutrino, puedes abrir YouTube", "Neutrino"), "puedes abrir YouTube")
        self.assertEqual(text.strip_wake("Neutrino, o tempo hoje", "Neutrino"), "o tempo hoje")
        self.assertEqual(text.strip_wake("What is a neutrino?", "Neutrino"), "What is a neutrino?")
        self.assertEqual(text.strip_wake("Hey Travis, play music", "Jarvis"), "play music")
        self.assertEqual(text.strip_wake("Service, restart the shell", "Jarvis"), "restart the shell")
        self.assertEqual(text.strip_wake("Service, restart the shell", "Neutrino"), "Service, restart the shell")
        # words_after(named=True): 3-word split and a 2-word split straddling t
        tokens = [" Han", " o", " trino", ",", " can", " you", " open", " YouTube"]
        times = [0.2, 0.4, 0.6, 0.7, 1.0, 1.1, 1.3, 1.5]
        self.assertEqual(text.words_after(tokens, times, 1.2, "Neutrino", named=True), "can you open YouTube")
        tokens2 = [" Hey", " New", " Trino", " what", " time"]
        times2 = [0.2, 0.4, 0.7, 0.9, 1.1]
        self.assertEqual(text.words_after(tokens2, times2, 0.5, "Neutrino", named=True), "what time")

    def test_variants_table_and_tapped_flap_line(self):
        self.assertEqual(set(text.NEUTRINO_VARIANTS), {"en", "es", "pt"})
        total = sum(len(v) for v in text.NEUTRINO_VARIANTS.values())
        self.assertGreater(total, 0)
        self.assertLess(total, 25)
        for lang, variants in text.NEUTRINO_VARIANTS.items():
            self.assertTrue(variants, lang)
            for v in variants:
                self.assertEqual(text.name_span(v, "Neutrino"), (0, len(v.split())), f"{lang}: {v}")
        lines = text.keyword_lines("Neutrino", {"NEUTRINO": "N UW0 T R IY1 N OW0"})
        self.assertIn("N UW1 D IY1 N OW0 @NEUTRINO", lines)


class Pauses(unittest.TestCase):
    """endpoint.py: when a spoken request is over. Frames are 80 ms; `run_turn` feeds speech probabilities, answers
    every Smart Turn question with `score` and the transcript check with `words`, and returns (rule, pause, ep)
    when the turn ends."""

    def run_turn(self, probs, score, pause="patient", words="what's the weather"):
        from atomvoice.endpoint import Endpoint
        ep = Endpoint(pause)
        for p in probs:
            if ep.voice(p):
                continue
            if ep.wants_score():
                ep.scored(score(ep.pause) if callable(score) else score)
            rule = ep.done()
            if rule and ep.needs_words(rule) and ep.words(words):
                continue                                 # (as the agent: the transcript ends mid-sentence)
            if rule:
                return rule, round(ep.pause, 2), ep
        return None, None, ep

    def speech(self, s):
        return [0.9] * round(s / 0.08)

    def quiet(self, s):
        return [0.05] * round(s / 0.08)

    def test_patient_is_the_default(self):
        man = json.loads((VOICE / "module.json").read_text())
        opt = next(o for o in man["config"] if o["key"] == "pause")
        self.assertEqual(opt["default"], "patient")
        self.assertEqual([o["value"] for o in opt["options"]], ["patient", "normal", "snappy"])
        from atomvoice import endpoint
        self.assertEqual(set(endpoint.PAUSES), {"patient", "normal", "snappy"})
        self.assertIs(endpoint.preset("nonsense"), endpoint.PAUSES["patient"])

    def test_limits(self):
        # unfinished: about 3 s; unsure: about 2 s; finished: not before 0.6 s of quiet, and only with a high score
        rule, pause, _ = self.run_turn(self.speech(1) + self.quiet(5), 0.05)
        self.assertEqual((rule, pause), ("unfinished", 3.04))
        rule, pause, _ = self.run_turn(self.speech(1) + self.quiet(5), 0.3)
        self.assertEqual((rule, pause), ("unsure", 2.0))
        rule, pause, _ = self.run_turn(self.speech(1) + self.quiet(5), 0.9)
        self.assertEqual(rule, "finished")
        self.assertGreaterEqual(pause, 0.6)
        self.assertLess(pause, 0.8)
        rule, _, _ = self.run_turn(self.speech(1) + self.quiet(5), 0.55)   # (0.55 is only "unsure" when patient)
        self.assertEqual(rule, "unsure")

    def test_presets_are_ordered(self):
        out = {}
        for name in ("snappy", "normal", "patient"):
            out[name] = [self.run_turn(self.speech(1) + self.quiet(5), s, name)[1] for s in (0.05, 0.3, 0.9)]
        self.assertLess(out["snappy"], out["normal"])
        self.assertLess(out["normal"], out["patient"])

    def test_rescored_as_the_pause_grows(self):
        # unsure at first, sure later: the later verdict ends it, without waiting the whole unsure limit
        rule, pause, ep = self.run_turn(self.speech(1) + self.quiet(5), lambda t: 0.3 if t < 1.0 else 0.95)
        self.assertEqual(rule, "finished")
        self.assertLess(pause, 1.5)
        self.assertGreater(len(ep.scores), 2)

    def test_dangling_word_waits_longest(self):
        rule, pause, ep = self.run_turn(self.speech(1) + self.quiet(5), 0.97, words="can you open the")
        self.assertEqual((rule, pause), ("unfinished", 3.04))
        self.assertTrue(ep.dangling)
        from atomvoice.endpoint import sounds_unfinished
        for done in ("turn off the lights.", "what's it for?", "por qué", "", "liga o ecrã"):
            self.assertFalse(sounds_unfinished(done), done)
        for open_ in ("open the", "and, um,", "quero ver a", "pon la"):
            self.assertTrue(sounds_unfinished(open_), open_)

    def test_resumed_word_resets_the_pause(self):
        # a soft word (0.4: under the "on" line, over the "off" line) after 1.5 s of thought counts as talking
        probs = self.speech(1) + self.quiet(1.5) + [0.4, 0.4, 0.4] + self.speech(0.5) + self.quiet(5)
        rule, pause, ep = self.run_turn(probs, 0.3)
        self.assertEqual((rule, pause), ("unsure", 2.0))      # measured from the resumed word, not the first stop
        self.assertEqual(ep.resumes, 1)
        # a lone soft blip in a pause is not a word
        rule, pause, ep = self.run_turn(self.speech(1) + self.quiet(1) + [0.4] + self.quiet(5), 0.3)
        self.assertEqual((rule, pause, ep.resumes), ("unsure", 2.0, 0))
        # and once talking, a softer frame doesn't start a pause
        rule, pause, _ = self.run_turn(self.speech(1) + [0.4] * 5 + self.quiet(5), 0.3)
        self.assertEqual(pause, 2.0)


class Numbers(unittest.TestCase):
    """Kokoro's lexicon has no digits and Supertonic garbles them in Portuguese: every number becomes words."""

    def test_language(self):
        """Each sentence is spoken in its own language; one too short to tell keeps the language last heard."""
        g = text.guess_language
        self.assertEqual(g("¿Puedes entender español?"), "es")
        self.assertEqual(g("No puedo encontrar ese comando."), "es")
        self.assertEqual(g("Não consigo encontrar esse comando."), "pt")
        self.assertEqual(g("Abre o Zen na televisão"), "pt")
        self.assertEqual(g("Done, it's paused.", "es"), "en")
        self.assertEqual(g("Canberra.", "es"), "es")

    def test_kokoro_hands_other_languages_to_supertonic(self):
        from unittest import mock
        from atomvoice import mouth
        v = object.__new__(mouth.Voice)
        v.engine, v.language, v.spec, v.threads = "kokoro", "en", "kokoro:bm_george", 1
        v.foreign = mock.Mock()
        v.foreign.render.return_value = ([0.0], 44100)
        self.assertEqual(v.render("Hola, ya está.", "es"), ([0.0], 44100))
        v.foreign.render.assert_called_once_with("Hola, ya está.", "es")

    def test_paths(self):
        """A file path is said as the file's name: a whole path read aloud is noise."""
        n = lambda t: norm.normalize(t, "en")  # noqa: E731
        self.assertEqual(n("It's in /tmp/claude-1000/x/scratchpad/headphones-poem.txt, and it rhymes."),
                         "It's in headphones poem, and it rhymes.")
        self.assertEqual(n("It's in ~/.config/plasma-rice."), "It's in plasma rice.")
        self.assertEqual(n("Tabs/spaces, and/or."), "Tabs spaces, and or.")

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


class TvFocusTools(unittest.TestCase):
    """Jarvis runs tv-focus status/on/off (fixed commands, no options); `on` darkens screens, so it asks first.
    The command is mocked: these tests never touch the displays."""

    def setUp(self):
        from atomvoice import tools
        self.tools = tools

    def test_actions_and_confirmation(self):
        acts = self.tools.ACTIONS
        self.assertFalse(acts["tv_focus_status"][2])
        self.assertTrue(acts["tv_focus_on"][2])             # screens go dark: spoken yes first
        self.assertFalse(acts["tv_focus_off"][2])           # the way back never waits on a question
        self.assertNotIn("tv_focus_toggle", acts)
        enum = next(t for t in self.tools.definitions(False) if t["name"] == "desktop_action")
        self.assertTrue({"tv_focus_status", "tv_focus_on", "tv_focus_off"} <= set(
            enum["input_schema"]["properties"]["action"]["enum"]))

    def test_fixed_command_lines(self):
        from unittest import mock
        out = json.dumps({"on": False, "available": False, "tv": None, "others": []})
        for action, cmd in (("tv_focus_status", "status"), ("tv_focus_on", "on"), ("tv_focus_off", "off")):
            with mock.patch.object(self.tools.subprocess, "run",
                                   return_value=mock.Mock(returncode=0, stdout=out, stderr="")) as run:
                self.tools.ACTIONS[action][1]()
            self.assertEqual(run.call_args.args[0], [str(self.tools.TV_FOCUS), cmd])

    def test_failure_is_reported(self):
        from unittest import mock
        with mock.patch.object(self.tools.subprocess, "run", return_value=mock.Mock(
                returncode=2, stdout="", stderr="no connected TV detected (use --tv <connector|id>)\n")):
            self.assertIn("no connected TV detected", self.tools.ACTIONS["tv_focus_on"][1]())

    def test_summaries(self):
        s = self.tools._tv_focus_summary
        tv = {"label": "Xiaomi TV", "connector": "HDMI-A-1", "enabled": True}
        on = s({"on": True, "available": True, "tv": tv, "others": [], "windows_saved": 3})
        self.assertIn("ON", on)
        self.assertIn("laptop", on)
        self.assertIn("tv_focus_off", on)
        off = s({"on": False, "available": True, "tv": tv,
                 "others": [{"label": "4K", "enabled": True}, {"label": "laptop", "enabled": False}]})
        self.assertIn("ready", off)
        self.assertIn("4K", off)
        self.assertNotIn("laptop", off)
        self.assertIn("no TV is connected", s({"on": False, "available": False, "tv": None, "others": []}))


class ReworkInvariants(unittest.TestCase):
    """Regression coverage for the voice rework: screen resolution, SentencePiece hotwords,
    localized fillers, background-work follow-up isolation, and per-turn language pinning."""

    def test_resolve_screen_multilingual_aliases(self):
        from atomvoice import desktop
        screens = [
            {"name": "DP-1", "label": "4K", "model": "ASUS VG27UQ1A", "is_tv": False, "is_laptop": False, "roles": ["left"]},
            {"name": "DP-3", "label": "1440p", "model": "ASUS VG27AQA1A", "is_tv": False, "is_laptop": False, "roles": ["main"]},
            {"name": "eDP-2", "label": "Laptop", "model": "Laptop", "is_tv": False, "is_laptop": True, "roles": ["laptop", "right"]},
            {"name": "HDMI-A-1", "label": "4K TV", "model": "Xiaomi Mi TV", "is_tv": True, "is_laptop": False, "roles": ["tv"]},
        ]
        for query, want in (("tv", "HDMI-A-1"), ("tele", "HDMI-A-1"), ("main", "DP-3"), ("principal", "DP-3"),
                            ("left", "DP-1"), ("esquerda", "DP-1"), ("laptop", "eDP-2"), ("4k", "DP-1"),
                            ("1440p", "DP-3"), ("HDMI-A-1", "HDMI-A-1")):
            got = desktop.resolve_screen(screens, query)
            self.assertEqual(got["name"] if got else None, want, query)

    def test_sentencepiece_hotword_encoding(self):
        # stdlib-only check without requiring onnxruntime
        import importlib.util
        import types
        with tempfile.TemporaryDirectory() as d:
            tok = Path(d) / "tokens.txt"
            tok.write_text("\n".join(["▁Ne 1", "ut 2", "rin 3", "o 4", "▁Ze 5", "n 6", "▁YouTube 7"]) + "\n",
                           encoding="utf-8")
            fake_np = types.SimpleNamespace()
            fake_ort = types.SimpleNamespace()
            saved = {k: sys.modules.get(k) for k in ("numpy", "onnxruntime", "atomvoice.ears")}
            try:
                sys.modules.setdefault("numpy", fake_np)
                sys.modules.setdefault("onnxruntime", fake_ort)
                from atomvoice import ears
                lines = ears.encode_hotwords(["Neutrino", "Zen", "YouTube", "MissingWord"], tok)
            finally:
                for k, v in saved.items():
                    if v is None:
                        sys.modules.pop(k, None)
                    else:
                        sys.modules[k] = v
            self.assertEqual(lines, ["▁Ne ut rin o", "▁Ze n", "▁YouTube"])

    def test_localized_fillers_and_subagent_end_guard(self):
        from atomvoice import claude_code

        class FakeAgent:
            cfg = {"language": "en"}
            heard_language = "es"
            want_end = False

        brain = claude_code.CodeBrain(FakeAgent())
        self.assertEqual(brain._filler("wait"), "Un momento.")
        self.assertEqual(brain._filler("job"), "En ello.")
        brain.agent.heard_language = "pt"
        self.assertEqual(brain._filler("wait"), "Um momento.")
        self.assertEqual(brain._filler("job"), "Já trato disso.")
        # Background subagent must not end the active user conversation
        brain.session = type("S", (), {"tasks": {"sub1"}, "busy": False})()
        msg = brain._run_tool("end_conversation", {})
        self.assertIn("ignored", msg)
        self.assertFalse(brain.agent.want_end)

    def test_no_followup_during_background_work_and_pinned_reply_language(self):
        import threading
        import types
        # Stub audio/onnx dependencies so agent.py imports cleanly in stdlib test env
        saved = {k: sys.modules.get(k) for k in ("sounddevice", "onnxruntime", "anthropic", "atomvoice.agent")}
        try:
            sys.modules.setdefault("sounddevice", types.SimpleNamespace())
            sys.modules.setdefault("onnxruntime", types.SimpleNamespace())
            sys.modules.setdefault("anthropic", types.SimpleNamespace())
            from atomvoice import agent as agent_mod
            ag = object.__new__(agent_mod.Agent)
            ag.cfg = {"follow_up": True, "language": "en"}
            ag.in_conversation = True
            ag.brain = type("B", (), {"working": lambda self: True})()
            ended = []
            captured = []
            ag.end_conversation = lambda quiet=False: ended.append(quiet)
            ag.begin_capture = lambda *a, **kw: captured.append((a, kw))
            ag._after_speaking(False)
            # Must go quietly idle (no un-gated follow-up mic) while background job runs
            self.assertEqual(ended, [True])
            self.assertEqual(captured, [])

            # Per-turn reply language stays pinned across sentences even with short English loanwords
            ag.heavy = threading.Event()
            ag.heavy.set()
            ag.heard_language = "es"
            ag._reply_lang = None
            spoken_langs = []
            ag.mouth = type("M", (), {"say": lambda self, txt, lang=None: spoken_langs.append((txt, lang))})()
            cancel = threading.Event()
            ag.speak("Modo TV Focus apagado, ya están todas las pantallas encendidas.", cancel)
            ag.speak("Zen browser is ready.", cancel)
            self.assertEqual([lang for _, lang in spoken_langs], ["es", "es"])

            # Neural wake keeps 1.44s preroll + named=True so continuous speech never clips the opening verb,
            # while hotkey wake uses a short 0.32s preroll without name cutting.
            ag.load_heavy = lambda: None
            ag.interrupt = lambda: None
            ag.cfg = {"duck": False, "chimes": False}
            ag.brain = type("B", (), {"warm": lambda self: None})()
            ag.wake = type("W", (), {"is_neural": True})()
            calls = []
            ag.begin_capture = lambda *a, **kw: calls.append(kw)
            ag.wake_up(by_name=False, from_wake=True)
            ag.wake_up()
            ag.wake = type("S", (), {"is_neural": False})()
            ag.wake_up(by_name=True, from_wake=True)
            self.assertEqual((calls[0]["preroll_s"], calls[0]["named"], calls[0]["by_name"]), (1.44, True, False))
            self.assertEqual((calls[1]["preroll_s"], calls[1]["named"], calls[1]["by_name"]), (0.32, False, False))
            self.assertEqual((calls[2]["preroll_s"], calls[2]["named"], calls[2]["by_name"]), (2.0, True, True))
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


class RoomProtocol(unittest.TestCase):
    """The voice room control speaks the same protocol as qml/Atom/RoomLight.qml (modules/README.md)."""

    def test_requests(self):
        from atomvoice import desktop
        lamp, hub = {"kind": "lamp"}, {"kind": "hub"}
        for driver, action, value, want in (
                (lamp, "off", "", ("/set", {"power": "off"})),
                (lamp, "set", "40%", ("/set", {"bright": 40})),
                (lamp, "set", "#ff0000", ("/set", {"hsv": [0, 100]})),
                (lamp, "set", "cozy", ("/set", {"scene": "cozy"})),
                (hub, "on", "", ("/api/strip", {"on": True})),
                (hub, "dim", "", ("/api/strip", {"bright": 20, "on": True})),
                (hub, "set", "cozy", None)):
            self.assertEqual(desktop._room_requests(driver, action, value), want, (driver, action, value))


class Guards(unittest.TestCase):
    def test_no_keys_into_a_terminal(self):
        from atomvoice import desktop
        saved = desktop._kwin
        try:
            desktop._kwin = lambda *a, **k: {"windows": [{"active": True, "app": "org.kde.konsole"}]}
            self.assertFalse(json.loads(desktop.desktop_input("type", text="rm -rf x"))["ok"])
        finally:
            desktop._kwin = saved


if __name__ == "__main__":
    unittest.main()
