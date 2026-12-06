"""The voice agent: one loop hears (wake word, then an utterance), one worker thinks and speaks.

    idle        only the wake word model runs (about 1 ms per 80 ms of sound)
    capture     after "hey Jarvis" (or Meta+Alt+J, or in a follow-up window, or for a yes/no): speech is
                transcribed as it comes; the turn ends when Smart Turn says the thought is complete
    busy        Claude is answering; "hey Jarvis" interrupts, and so does talking when barge-in is on

After an answer it listens a few more seconds for a reply (follow-up), so a conversation needs the name once.
Other apps are ducked from the wake until the conversation ends.

The speech-to-text and voice models (about 1.2 GB of RAM together) load when they're first needed and unload
after ten quiet minutes. While they load, what the user says is kept and transcribed as soon as they're ready.
"""
import collections
import ctypes
import gc
import json
import logging
import os
import queue
import socket
import subprocess
import threading
import time

import numpy as np

from . import config
from .audio import FRAME, RATE, Ducker, Mic, Speaker, chime, pick_source, source_muted
from .brain import Brain
from .claude_code import CodeBrain
from .ears import Stt, Turn, Vad, Wake
from .jobs import Jobs
from .mouth import Mouth, Voice, voice_for
from .text import guess_language, is_yes, strip_wake

log = logging.getLogger("atomvoice")

F = FRAME / RATE                    # seconds per frame (0.08)
FOLLOW_UP_S = 7.0
ONSET_S = 6.0                       # after a wake: how long to wait for the first word
MAX_UTTERANCE_S = 40.0
UNLOAD_AFTER_S = 600.0              # quiet time before the big models are freed
STATE_LOCK = threading.Lock()       # (state.json is written from several threads)


def _frames(seconds):
    return int(round(seconds / F))


class Agent:
    def __init__(self):
        self.cfg = config.load()
        self.cfg_mtime = config.settings_mtime()
        self.name = str(self.cfg.get("name") or "Jarvis")
        self.speaker = Speaker()
        self.ducker = Ducker()
        self.voice = None               # the big two load on demand (load_heavy) and unload when quiet
        self.stt = None
        self.heavy = threading.Event()  # set while both are loaded
        self.loading = False
        self.backlog = None             # capture audio kept while the STT loads
        self.cut_at = None              # stream time of the wake: earlier words are the wake phrase
        self.last_active = time.monotonic()
        self.mouth = Mouth(self.speaker)
        self.wake = Wake(float(self.cfg.get("wake_threshold") or 0.5))
        self.vad = Vad()
        self.turn = Turn()
        self.jobs = Jobs(self.on_job_done, self.name)
        self.brain = self._make_brain()
        self.mic = Mic()

        self.lock = threading.RLock()
        self.mode = "idle"              # idle | capture | busy
        self.purpose = None             # capture: "command" | "confirm"
        self.in_conversation = False
        self.cancel = threading.Event()
        self.want_end = False
        self.confirm_box = None
        self.inbox = queue.Queue()
        self.preroll = collections.deque(maxlen=_frames(0.64))
        self.n = 0                      # frames heard
        self.heard = ""
        self.said = ""
        self.heard_language = self.cfg.get("language") or "en"   # what they last spoke: the answers follow it
        self.muted = False
        self.no_key = False
        self.state_out = ""
        config.RUNTIME.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- the hearing loop (main thread)
    def run(self):
        threading.Thread(target=self._worker, name="worker", daemon=True).start()
        threading.Thread(target=self._control, name="control", daemon=True).start()
        self._check_key()
        if os.environ.get("ATOM_VOICE_FIRST_RUN") == "1":
            self.inbox.put(("announce", f"Hello, I'm {self.name}. Say hey {self.name} whenever you need me."))
        last_check = 0.0
        while True:
            if not self.mic.alive:
                if not self._open_mic():
                    time.sleep(5)
                    continue
            frame = self.mic.read()
            now = time.monotonic()
            if now - last_check > 2:
                last_check = now
                try:                            # housekeeping: a bug here must not take the agent down
                    self._maybe_reload()
                    self._maybe_unload(now)
                    self.brain.tidy(self.in_conversation)
                    self._write_state()
                except Exception:
                    log.exception("housekeeping failed")
            if frame is None:
                continue
            self.n += 1
            self.preroll.append(frame)
            with self.lock:
                mode = self.mode
            if mode == "capture":
                self._capture_frame(frame)
            else:
                self._watch_frame(frame, mode)

    def _open_mic(self):
        try:
            src = pick_source(str(self.cfg.get("mic") or ""))
        except Exception as e:
            log.warning("can't list sources: %s", e)
            return False
        if not src:
            self._set_state(mic="none (the default input is a Bluetooth headset or missing)")
            return False
        try:
            self.mic.start(src)
            self.muted = source_muted(src)
            if self.muted:
                log.warning("the microphone %s is muted: I can't hear the wake word until it's unmuted", src)
            return True
        except Exception as e:
            log.warning("can't open %s: %s", src, e)
            return False

    def _watch_frame(self, frame, mode):
        """idle or busy: the wake word, and barge-in while speaking."""
        score = self.wake.score(frame)
        if score >= self.wake.threshold:
            log.info("wake word (%.2f)", score)
            self.wake.reset()
            self.wake_up()
            return
        if mode == "busy" and self.cfg.get("barge_in") and self.speaker.busy():
            if self.vad.prob(frame) >= 0.6:
                self.barge += 1
                if self.barge >= 4:                     # 320 ms of the user talking over it
                    log.info("barge-in")
                    self.interrupt()
                    self.begin_capture("command", ONSET_S, preroll=True)
            else:
                self.barge = 0

    barge = 0

    def wake_up(self):
        """The wake word, Meta+Alt+J or `atom-voice wake`: stop whatever it's doing and listen."""
        self.load_heavy()
        threading.Thread(target=self.brain.warm, name="warm", daemon=True).start()
        self.interrupt()
        if self.cfg.get("duck", True):
            threading.Thread(target=self.ducker.duck, daemon=True).start()
        if self.cfg.get("chimes", True):
            chime(self.speaker, "listen")
        self.in_conversation = True
        self.begin_capture("command", ONSET_S, preroll=True, skip=_frames(0.3), cut=True)

    def new_cancel(self):
        """A fresh cancel flag for the next answer or announcement (an old one stays set, so a stale answer
        still finishing in the background can never speak)."""
        with self.lock:
            self.cancel = threading.Event()
            return self.cancel

    def interrupt(self):
        self.cancel.set()
        self.mouth.stop()
        box = self.confirm_box
        if box:
            box.put("")

    # ---------------------------------------------------------------- the big models: load on demand, free when quiet
    def load_heavy(self):
        """Start loading the STT and the voice in the background (no-op when loaded or loading)."""
        with self.lock:
            self.last_active = time.monotonic()
            if self.heavy.is_set() or self.loading:
                return
            self.loading = True
        threading.Thread(target=self._load_heavy, name="loader", daemon=True).start()

    def _load_heavy(self):
        t = time.monotonic()
        cfg = self.cfg
        out = {}

        def stt():
            out["stt"] = Stt(language="auto")          # (it hears English, Spanish and Portuguese alike)
        try:
            th = threading.Thread(target=stt, daemon=True)
            th.start()                                   # (the two load side by side: ~2 s instead of ~3.5)
            voice = Voice(cfg.get("voice"), cfg.get("language") or "en")
            th.join()
            if "stt" not in out:
                raise RuntimeError("the speech-to-text model didn't load")
            with self.lock:
                self.stt = out["stt"]
                self.voice = voice
                self.mouth.voice = voice
                self.heavy.set()
            log.info("speech models loaded in %.1fs", time.monotonic() - t)
        except Exception as e:
            log.exception("can't load the speech models: %s", e)
        finally:
            with self.lock:
                self.loading = False

    def _maybe_unload(self, now):
        with self.lock:
            if self.mode != "idle" or self.in_conversation or self.mouth.busy() or not self.inbox.empty():
                self.last_active = now
                return
            if not self.heavy.is_set() or self.loading or now - self.last_active < UNLOAD_AFTER_S:
                return
            self.heavy.clear()
            self.stt = None
            self.voice = None
            self.mouth.voice = None
        gc.collect()
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)      # (hand the freed arenas back to the system)
        except OSError:
            pass
        log.info("speech models unloaded after %d quiet minutes", UNLOAD_AFTER_S // 60)

    def _stt_ready(self):
        """Under the lock: True once the STT is streaming this capture (feeding it any audio kept meanwhile)."""
        if self.backlog is None:
            return True
        if self.stt is None:
            return False
        self.stt.begin(np.concatenate(self.backlog))
        self.backlog = None
        return True

    # ---------------------------------------------------------------- capturing an utterance
    def begin_capture(self, purpose, onset_s, preroll=False, skip=0, cut=False):
        """Listen for an utterance. preroll = start with the last 0.64 s (the words may have begun already);
        cut = after a wake: words that began before this moment are the wake phrase, so they're dropped."""
        self.load_heavy()
        with self.lock:
            self.vad.reset()
            pre = np.concatenate(list(self.preroll)) if preroll and self.preroll else np.zeros(int(RATE * 0.4),
                                                                                                np.float32)
            lead = np.concatenate([np.zeros(int(RATE * 0.3), np.float32), pre])   # (the STT drops words without it)
            self.cut_at = len(lead) / RATE if cut and preroll else None
            self.backlog = [lead]
            self._stt_ready()
            self.utt = [pre]
            self.purpose = purpose
            self.started = False
            self.voiced = 0
            self.last_voice = self.n
            self.cap_start = self.n
            self.deadline = self.n + _frames(onset_s)
            self.skip_until = self.n + skip
            self.turn_checked = False
            self.turn_prob = 0.0
            self.mode = "capture"
        self._set_state()

    def _capture_frame(self, frame):
        with self.lock:
            if self.mode == "capture":
                self._capture_step(frame)

    def _capture_step(self, frame):
        if self.backlog is not None:
            self.backlog.append(frame)
            ready = self._stt_ready()
        else:
            self.stt.feed(frame)
            ready = True
        self.utt.append(frame)
        p = self.vad.prob(frame)
        if self.n < self.skip_until:
            p = 0.0
        if not self.started:
            self.voiced = self.voiced + 1 if p >= 0.5 else 0
            if self.voiced >= 2:
                self.started = True
                self.last_voice = self.n
                self.turn_checked = False
            elif self.n >= self.deadline:
                self._end_capture()
            return
        if p >= 0.5:
            self.last_voice = self.n
            self.turn_checked = False
            return
        silence = (self.n - self.last_voice) * F
        long = (self.n - self.cap_start) * F > MAX_UTTERANCE_S
        if silence >= 0.24 and not self.turn_checked:
            self.turn_checked = True
            self.turn_prob = self.turn.done_prob(np.concatenate(self.utt))
        done = (self.turn_checked and self.turn_prob >= 0.5) or silence >= (1.0 if self.turn_prob >= 0.15 else 1.8)
        if (done or long) and not ready:
            return                               # (the STT is still loading: the audio waits in the backlog)
        if done or long:
            if self.purpose == "command" and not strip_wake(self.stt.partial(self.cut_at, self.name), self.name) \
                    and self.n < self.deadline and not long:
                self.started = False             # only "hey Jarvis" so far: keep waiting for the request
                self.voiced = 0
                return
            self._end_capture()

    def _end_capture(self):
        with self.lock:
            # (no speech started before the STT loaded: there's nothing to transcribe)
            full = self.stt.finish() if self._stt_ready() else ""
            text = self.stt.text_after(self.cut_at, self.name) if full and self.cut_at else full
            self.backlog = None
            purpose, self.purpose = self.purpose, None
            self.mode = "busy"
        heard = strip_wake(text, self.name)
        log.info("heard: %r%s", text, f" (with the wake phrase: {full!r})" if full != text else "")
        self.heard = heard
        self.heard_language = guess_language(heard, self.heard_language)
        if purpose == "confirm":
            box = self.confirm_box
            if box:
                box.put(heard)
            return
        if not heard or len(heard) < 2:
            self.end_conversation()
            return
        self.inbox.put(("utterance", heard, None))
        self._set_state()

    def end_conversation(self, quiet=False):
        with self.lock:
            self.mode = "idle"
            self.purpose = None
            was = self.in_conversation
            self.in_conversation = False
        self.wake.reset()
        waiting = self.brain.working()           # ("one moment": more is coming)
        if was and not quiet and not waiting and self.cfg.get("chimes", True):
            chime(self.speaker, "done")
        threading.Thread(target=lambda: (self.speaker.wait(5), self.ducker.restore()), daemon=True).start()
        self._set_state()

    # ---------------------------------------------------------------- thinking and speaking (worker thread)
    def speak(self, text, cancel):
        if cancel.is_set():
            return
        if not self.heavy.is_set():
            self.load_heavy()                    # (an announcement after a quiet spell: the mouth waits for it)
        self.said = text
        self.mouth.say(text, guess_language(text, self.heard_language))   # (it answers in the language it heard)

    def _worker(self):
        while True:
            item = self.inbox.get()
            kind = item[0]
            with self.lock:
                capturing = self.mode == "capture"
            if kind in ("announce", "job", "brain") and capturing:
                time.sleep(0.5)                 # (the user is talking: hold the news)
                self.inbox.put(item)
                continue
            try:
                if kind == "utterance":
                    self._answer(item[1], item[2])
                elif kind == "announce":
                    self._announce(item[1])
                elif kind == "job":
                    self._job_done(item[1])
                elif kind == "brain":
                    self._brain_turn()
            except Exception as e:
                log.exception("worker: %s", e)
                self._trouble(e)

    def _answer(self, text, reply):
        cancel = self.new_cancel()
        self.mouth.spoken = []
        with self.lock:
            self.mode = "busy"
        self._set_state()
        if self.no_key:
            self._check_key()
        if self.no_key:
            self.speak(self.brain.missing, cancel)
            out = {"end": True}
        else:
            out = self.brain.respond(text, cancel)
        self.mouth.wait()
        if reply:
            reply.put(" ".join(self.mouth.spoken))
        if cancel.is_set():
            return                              # (interrupted: the hearing loop has taken over)
        self._after_speaking(out.get("end"))

    def _after_speaking(self, end):
        if end or not self.cfg.get("follow_up", True) or not self.in_conversation:
            self.end_conversation()
            return
        time.sleep(0.2)                         # (the tail of its own voice)
        self.mic.drain()
        self.begin_capture("command", FOLLOW_UP_S)

    def _announce(self, text):
        cancel = self.new_cancel()
        with self.lock:
            idle = self.mode == "idle"
            self.mode = "busy"
        if idle and self.cfg.get("duck", True):
            self.ducker.duck()
        self.mouth.spoken = []
        self.speak(text, cancel)
        self.mouth.wait()
        if idle:
            self.end_conversation(quiet=True)
        else:
            with self.lock:
                self.mode = "busy"

    def _brain_turn(self):
        """Claude Code spoke up by itself (a background subagent finished): say it, then listen for a reply."""
        cancel = self.new_cancel()
        self.mouth.spoken = []
        with self.lock:
            was_idle = self.mode == "idle"

        def before_speaking():
            with self.lock:
                self.mode = "busy"
            if was_idle and self.cfg.get("duck", True):
                self.ducker.duck()
            self.in_conversation = True          # (so a reply needs no wake word)
            self._set_state()
        out = self.brain.background_turn(cancel, before_speaking)
        if not out.get("spoke"):
            return
        self.mouth.wait()
        if cancel.is_set():
            return
        self._after_speaking(out.get("end"))

    def _job_done(self, job):
        """A subagent finished: the brain tells the user the outcome in a few words (a quick lookup was announced
        with "one moment", so it comes back without a chime or a notification)."""
        quick = job.get("size") == "quick"
        if not quick:
            subprocess.run(["notify-send", "-a", "Voice Agent", "-i", "audio-input-microphone",
                            f"Claude Code: {job['title']} ({job['status']})",
                            job["spoken"] + "\n\nFull result: ~/.local/state/rice/voice/jobs/"],
                           capture_output=True, timeout=5, check=False)
        cancel = self.new_cancel()
        with self.lock:
            was_idle = self.mode == "idle"
            self.mode = "busy"
        self._set_state()
        if was_idle and self.cfg.get("duck", True):
            self.ducker.duck()
        if not quick and self.cfg.get("chimes", True):
            chime(self.speaker, "job")
        self.mouth.spoken = []
        self.in_conversation = True              # (so a reply needs no wake word)
        out = {"end": False}
        try:
            if self.no_key:
                raise RuntimeError("no API key")
            self.brain.spoken_this_turn = False
            out = self.brain.job_finished(job, cancel)
        except Exception as e:
            log.warning("the brain couldn't report job %s: %s", job["id"], e)
        if not self.brain.spoken_this_turn and not cancel.is_set():
            self.speak(job["spoken"], cancel)    # (the subagent's own SPOKEN line)
        self.mouth.wait()
        if cancel.is_set():
            return
        self._after_speaking(out.get("end"))

    def _trouble(self, e):
        import anthropic
        msg = getattr(e, "spoken", None) or "Something went wrong."
        if isinstance(e, anthropic.AuthenticationError):
            msg = "My API key was refused."
            self.no_key = True
        elif isinstance(e, anthropic.RateLimitError):
            msg = "Rate limited. Try again in a minute."
        elif isinstance(e, anthropic.APIConnectionError):
            msg = "I can't reach Anthropic."
        elif isinstance(e, anthropic.APIStatusError) and "credit balance" in str(e).lower():
            msg = "The API account is out of credits."
        cancel = self.new_cancel()
        if self.cfg.get("chimes", True):
            chime(self.speaker, "error")
        self.mouth.spoken = []
        self.speak(msg, cancel)
        self.mouth.wait()
        self.end_conversation(quiet=True)

    def _make_brain(self):
        """Claude Code (its harness, on the user's sign-in) unless the settings ask for the API or it's missing."""
        if self.cfg.get("engine", "claude_code") == "claude_code":
            brain = CodeBrain(self)
            if brain.available():
                return brain
            log.warning("Claude Code isn't installed: using the Claude API")
        return Brain(self)

    def _check_key(self):
        if self.brain.engine == "claude_code":
            self.no_key = not self.brain.available()
            return
        try:
            key = config.api_key()
        except Exception as e:
            log.warning("%s", e)
            key = None
        profile = (config.HOME / ".config/anthropic/credentials").is_dir()
        self.no_key = not (key or os.environ.get("ANTHROPIC_API_KEY") or profile)
        if self.no_key:
            log.warning("no Anthropic credentials: run `atom-voice key` (or `ant auth login`)")
        elif self.brain.client is None or key:
            self.brain.client = None             # (reconnects with the key on the next answer)

    # ---------------------------------------------------------------- confirmations, timers, jobs
    def confirm(self, question, cancel):
        """Ask out loud and wait for a spoken answer; True only for a clear yes."""
        self.speak(question, cancel)
        self.mouth.wait()
        if cancel.is_set():
            return False
        box = queue.Queue()
        self.confirm_box = box
        time.sleep(0.15)
        self.mic.drain()
        self.begin_capture("confirm", 6.0)
        try:
            answer = box.get(timeout=25)
        except queue.Empty:
            answer = ""
        self.confirm_box = None
        with self.lock:
            self.mode = "busy"
        ok = is_yes(answer) and not cancel.is_set()
        log.info("confirm %r -> %r: %s", question, answer, ok)
        return ok

    def timer(self, seconds, label):
        t = threading.Timer(seconds, lambda: self.inbox.put(("announce", f"Reminder: {label}.")))
        t.daemon = True
        t.start()

    def on_job_done(self, job):
        self.inbox.put(("job", job))

    # ---------------------------------------------------------------- settings, state, control socket
    def _maybe_reload(self):
        m = config.settings_mtime()
        if m == self.cfg_mtime:
            return
        self.cfg_mtime = m
        old, self.cfg = self.cfg, config.load()
        if (old.get("voice"), old.get("language")) != (self.cfg.get("voice"), self.cfg.get("language")):
            engine, _ = voice_for(self.cfg.get("voice"), self.cfg.get("language") or "en")
            if not (config.model_path(engine) / ".ok").exists():
                log.info("the new voice needs the %s model: restarting to download it", engine)
                os._exit(75)                     # (systemd restarts the unit; the launcher downloads it)
            threading.Thread(target=self._swap_voice, daemon=True).start()
        self.wake.threshold = float(self.cfg.get("wake_threshold") or 0.5)
        if old.get("engine") != self.cfg.get("engine"):
            brain, self.brain = self.brain, self._make_brain()
            threading.Thread(target=brain.close, daemon=True).start()
            self._check_key()
        elif old != self.cfg:
            self.brain.reset()                   # (the next conversation picks the changes up)
        if old != self.cfg:
            log.info("settings reloaded")

    def _swap_voice(self):
        if not self.heavy.is_set():
            return                               # (the next load picks the new voice up)
        v = Voice(self.cfg.get("voice"), self.cfg.get("language") or "en")
        with self.lock:
            if self.heavy.is_set():
                self.voice = v
                self.mouth.voice = v

    def _set_state(self, **extra):
        with self.lock:
            mode = self.mode
        state = {"idle": "idle", "capture": "listening",
                 "busy": "speaking" if self.speaker.busy() else "thinking"}[mode]
        doc = {"state": state, "mic": self.mic.source or extra.get("mic", "none"), "muted": self.muted,
               "no_key": self.no_key, "engine": self.brain.engine, "models": "loaded" if self.heavy.is_set() else
               "loading" if self.loading else "unloaded", "heard": self.heard, "said": self.said,
               "jobs": self.jobs.summary(),
               "ts": time.time()}
        text = json.dumps(doc)
        with STATE_LOCK:
            if text != self.state_out:
                self.state_out = text
                tmp = config.RUNTIME / "state.json.tmp"
                try:
                    tmp.write_text(text)
                    tmp.replace(config.RUNTIME / "state.json")
                except OSError as e:                     # (the bar's status only: never worth stopping for)
                    log.warning("can't write state.json: %s", e)
        return doc

    def _write_state(self):
        try:
            if self.mic.source:
                self.muted = source_muted(self.mic.source)
        except Exception:
            pass
        self._set_state()

    def _control(self):
        path = config.RUNTIME / "control.sock"
        path.unlink(missing_ok=True)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(path))
        os.chmod(path, 0o600)
        srv.listen(4)
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        with conn:
            try:
                data = b""
                while not data.endswith(b"\n"):
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                req = json.loads(data or b"{}")
                cmd = req.get("cmd")
                if cmd == "wake":
                    self.wake_up()
                    out = {"ok": True}
                elif cmd == "stop":
                    self.interrupt()
                    self.end_conversation(quiet=True)
                    out = {"ok": True}
                elif cmd == "say":
                    self.inbox.put(("announce", str(req.get("text", ""))))
                    out = {"ok": True}
                elif cmd == "ask":
                    reply = queue.Queue()
                    self.in_conversation = True
                    self.inbox.put(("utterance", str(req.get("text", "")), reply))
                    out = {"said": reply.get(timeout=110)}
                elif cmd == "status":
                    out = self._set_state()
                else:
                    out = {"error": f"unknown command {cmd!r}"}
            except Exception as e:
                out = {"error": str(e)}
            conn.sendall((json.dumps(out) + "\n").encode())
