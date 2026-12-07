"""The voice agent: one loop hears (wake word, then an utterance), one worker thinks and speaks.

    idle        only the wake word model runs (~1-2 ms per 80 ms of sound)
    capture     after its name (trained neural wake model, Meta+Alt+J, follow-up, or yes/no): audio is buffered
                with zero STT CPU burn; when endpoint.py's pause rules say the thought is complete, offline
                Parakeet TDT v3 decodes the whole utterance once (~0.35 s)
    busy        Claude is answering; its wake word interrupts, and so does talking when barge-in is on. While
                background jobs run, it stays quietly on wake-word-only idle so ambient talk never aborts work.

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
from .audio import FRAME, RATE, Ducker, Mic, Speaker, chime, frame_db, loudness, mic_level, pick_source, source_muted
from .brain import Brain
from .claude_code import CodeBrain
from .ears import CustomWake, Spotter, Stt, Turn, Vad, Wake, custom_wake_path
from .endpoint import VAD_ON, Endpoint
from .guard import judge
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
        self.cut_named = False          # (the spotter woke it, late: the cut goes after the name instead)
        self.last_active = time.monotonic()
        self.mouth = Mouth(self.speaker)
        self.wake = self._make_wake()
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
        self.preroll = collections.deque(maxlen=_frames(2.0))
        self.n = 0                      # frames heard
        self.heard = ""
        self.said = ""
        self.heard_language = self.cfg.get("language") or "en"   # what they last spoke: the answers follow it
        self._reply_lang = None         # pinned per reply so technical loanwords don't flip TTS mid-turn
        self.ep = None                  # capture: the pause rules for this utterance (endpoint.Endpoint)
        self.carry = ""                 # capture: what was heard before a pause that wasn't the end after all
        self.by_name = False            # capture: fallback phone spotter woke it (guard.judge checks those)
        self.seen = ""                  # capture: the raw transcript of the segments before a pause that went on
        self.peak_db = -90.0            # capture: loudest mic frame dBFS (for logs)
        self._last_near_log = 0.0       # idle: throttle near-miss wake telemetry
        self.turn_seq = 0
        self.muted = False
        self.no_key = False
        self.state_out = ""
        self.speech = None              # the speech clip playing now: {t0, hz, env} (the top strip's light follows it)
        self.level = 0.0                # capture: how loud the user is now, 0..1 in tenths (the light ripples with it)
        self.waiting = None             # capture, before the first word: {since, until (epoch s), follow}
        self.shown = (0.0, None)        # (level, waiting) as the state file last said them
        self.speaker.on_clip = self._on_clip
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
            if mode == "busy" and self.speaker.busy() and self._saying_name():
                return                                  # (it heard itself say its own name)
            log.info("wake word (%.2f, mic %.1f dBFS)", score, frame_db(frame))
            self.wake.reset()
            self.wake_up(by_name=not getattr(self.wake, "is_neural", False), from_wake=True)
            return
        raw = getattr(self.wake, "last_raw", 0.0)
        if mode == "idle" and getattr(self.wake, "is_neural", False) and 0.25 <= raw < self.wake.threshold:
            now = time.monotonic()
            if now - self._last_near_log > 3.0:
                self._last_near_log = now
                log.info("wake near-miss (%.2f < %.2f, mic %.1f dBFS)", raw, self.wake.threshold, frame_db(frame))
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

    def _make_wake(self):
        """Trained neural model for Jarvis or any custom name trained via `atom-voice train-wake`;
        falls back to the phone keyword spotter only for untrained custom names."""
        sensitivity = float(self.cfg.get("wake_threshold") or 0.5)
        if self.name.strip().lower() == "jarvis":
            return Wake(sensitivity)
        custom = custom_wake_path(self.name)
        if custom.is_file() and config.model_path("oww_mel").is_file() and config.model_path("oww_emb").is_file():
            return CustomWake(custom, threshold=sensitivity)
        log.info("no trained neural wake model at %s (run `atom-voice train-wake` for better accuracy)", custom)
        return Spotter(self.name, sensitivity)

    def _saying_name(self):
        """True while what it's saying (its last two sentences) has its own name in it."""
        said = " ".join(self.mouth.spoken[-2:]).lower()
        return self.name.lower() in said

    def wake_up(self, by_name=False, from_wake=False):
        """The wake word, Meta+Alt+J or `atom-voice wake`: stop whatever it's doing and listen.
        Neural wake models (Wake / CustomWake) fire ~0.25-0.4s after the name, so continuous speech
        ("Neutrino, deactivate TV focus mode") has already started its first verb before the trigger:
        keep 1.44s preroll with `named=True` so STT cuts cleanly right after the wake name without
        clipping the opening verb, while keeping `by_name=False` so guard never drops valid requests.
        The fallback phone spotter fires ~0.7s late (`preroll_s=2.0, by_name=True`). Hotkey/CLI wake
        has no spoken wake phrase (`preroll_s=0.32, named=False`)."""
        self.load_heavy()
        threading.Thread(target=self.brain.warm, name="warm", daemon=True).start()
        self.interrupt()
        if self.cfg.get("duck", True):
            threading.Thread(target=self.ducker.duck, daemon=True).start()
        if self.cfg.get("chimes", True):
            chime(self.speaker, "listen")
        self.in_conversation = True
        if from_wake and not getattr(self.wake, "is_neural", False) and by_name:
            self.begin_capture("command", ONSET_S, preroll=True, cut=True, preroll_s=2.0, named=True, by_name=True)
        elif from_wake:
            self.begin_capture("command", ONSET_S, preroll=True, skip=_frames(0.16), cut=True,
                               preroll_s=1.44, named=True, by_name=False)
        else:
            self.begin_capture("command", ONSET_S, preroll=True, skip=_frames(0.16), cut=True,
                               preroll_s=0.32, named=False, by_name=False)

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
            out["stt"] = Stt(language="auto", hotwords=[self.name])   # (Parakeet-v3 EN/ES/PT + hotwords)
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
    def begin_capture(self, purpose, onset_s, preroll=False, skip=0, cut=False, carry="", preroll_s=0.64,
                      named=False, by_name=False, follow=False):
        """Listen for an utterance. preroll = start with the last `preroll_s` (the words may have begun already);
        cut = after a wake: words that began before this moment are the wake phrase, so they're dropped (named:
        everything up to the name is);
        carry = the request so far, when the user went on talking after it seemed to end (they're mid-word);
        follow = a follow-up after an answer (the state file says how long it waits for a first word)."""
        self.load_heavy()
        with self.lock:
            self.carry = carry
            self.by_name = by_name
            self.seen = ""
            self.peak_db = -90.0
            if not carry:
                self.vad.reset()
            pre = np.concatenate(list(self.preroll)[-_frames(preroll_s):]) if preroll and self.preroll else np.zeros(int(RATE * 0.4),
                                                                                                np.float32)
            lead = np.concatenate([np.zeros(int(RATE * 0.3), np.float32), pre])   # (the STT drops words without it)
            self.cut_at = len(lead) / RATE if cut and preroll else None
            self.cut_named = bool(named and self.cut_at)
            self.backlog = [lead]
            self._stt_ready()
            self.utt = [pre]
            self.purpose = purpose
            self.started = bool(carry)
            self.ep = Endpoint(self.cfg.get("pause")) if carry else None
            self.voiced = 0
            self.last_voice = self.n
            self.cap_start = self.n
            self.deadline = self.n + _frames(onset_s)
            self.skip_until = self.n + skip
            self.end_rule = None
            self.final = None                   # (full, text): the transcript, already decoded once
            if named and preroll and not carry:  # (late phone spotter only: speech may already have begun)
                tail = list(self.preroll)[-_frames(0.56):]
                if sum(self.vad.prob(f) >= VAD_ON for f in tail) >= 2:
                    self.started = True
                    self.ep = Endpoint(self.cfg.get("pause"))
            now = time.time()
            self.level = 0.0
            self.waiting = None if self.started else {"since": round(now, 2), "until": round(now + onset_s, 2),
                                                      "follow": follow}
            self.mode = "capture"
        self._set_state()

    def _capture_frame(self, frame):
        with self.lock:
            if self.mode == "capture":
                self._capture_step(frame)
            shown = (self.level, self.waiting)
        if shown != self.shown:                  # (the light ripples with the voice: tell it as the level changes)
            self._set_state()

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
        if p >= VAD_ON:
            self.peak_db = max(self.peak_db, frame_db(frame))
        self.level = round(mic_level(frame) * min(1.0, p / VAD_ON), 1)   # (speech only, not keys or a fan)
        if not self.started:
            self.voiced = self.voiced + 1 if p >= VAD_ON else 0
            if self.voiced >= 2:
                self.started = True
                self.waiting = None
                self.last_voice = self.n
                self.ep = Endpoint(self.cfg.get("pause"))
            elif self.n >= self.deadline:
                self.end_rule = "no speech"
                self._end_capture()
            return
        ep = self.ep
        if ep.voice(p):
            self.last_voice = self.n
            return
        long = (self.n - self.cap_start) * F > MAX_UTTERANCE_S
        if ep.wants_score():                     # (Smart Turn's verdict, again every 0.4 s while the pause grows)
            ep.scored(self.turn.done_prob(np.concatenate(self.utt)))
        rule = ep.done() or ("max length" if long else None)
        if rule is None:
            return
        if not ready:
            return                               # (the STT is still loading: the audio waits in the backlog)
        if self.purpose == "command" and rule != "max length" and not self._decode_or_continue(rule):
            return
        self.end_rule = rule
        self._end_capture()

    def _decode_or_continue(self, rule):
        """Under the lock, decode once at the pause boundary. Returns False to keep listening when:
        (a) only the wake phrase was spoken so far and onset time remains, or
        (b) the transcript ends on a dangling word ('open the', 'y', 'para').
        Otherwise saves `(full, text)` in `self.final` and returns True to end capture."""
        full = self.stt.finish()
        text = self.stt.text_after(self.cut_at, self.name, self.cut_named) if full and self.cut_at else full
        clean = strip_wake(text, self.name)
        if not self.carry and not clean and self.n < self.deadline:
            log.info("wake-only pause (%r): waiting for the request", full)
            self.started = False
            self.voiced = 0
            self.ep = None
            self.cut_at = None
            self.cut_named = False
            self.utt = []
            self.stt.begin(np.zeros(int(RATE * 0.2), np.float32))
            rem = max(0.5, (self.deadline - self.n) * F)
            now = time.time()
            self.waiting = {"since": round(now, 2), "until": round(now + rem, 2), "follow": False}
            return False
        if self.ep.needs_words(rule) and self.ep.words(clean):
            log.info("heard so far: %r (it ends mid-sentence: listening on)", text)
            self.seen = f"{self.seen} {full}".strip()
            self.carry = f"{self.carry} {clean}".strip()
            self.cut_at = None
            self.cut_named = False
            self.stt.begin(np.zeros(int(RATE * 0.2), np.float32))
            return False
        self.final = (full, text)
        return True

    def _end_capture(self):
        with self.lock:
            if self.final:
                full, text = self.final
            elif self.end_rule == "no speech":
                full, text = "", ""
                if self.stt:
                    self.stt._buf = None
            else:
                full = self.stt.finish() if self._stt_ready() else ""
                text = self.stt.text_after(self.cut_at, self.name, self.cut_named) if full and self.cut_at else full
            self.final = None
            self.backlog = None
            purpose, self.purpose = self.purpose, None
            by_name, seen = self.by_name, self.seen
            self.mode = "busy"
        heard = strip_wake(text, self.name)
        log.info("heard: %r%s", text, f" (with the wake phrase: {full!r})" if full != text else "")
        carry, self.carry = self.carry, ""
        if carry:
            heard = f"{carry} {heard}".strip() if heard else carry   # (a cough after the pause: the request stands)
        self._log_turn(purpose, heard, carry)
        if purpose == "command" and len(heard) >= 2 and self.cfg.get("guard", True):
            verdict = judge(f"{seen} {full}".strip(), heard, self.name, by_name)
            if not verdict.answer:                  # (noise, a story, talk to somebody else: it stays quiet)
                log.info("not for me (%s): %r", verdict.why, heard)
                self.heard = ""
                self.end_conversation()
                return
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
        with self.lock:
            self.turn_seq += 1
            seq = self.turn_seq
        self.inbox.put(("utterance", heard, None, seq))
        self._set_state()

    def _log_turn(self, purpose, heard, carry):
        """One line per utterance: which rule ended it, pause, Smart Turn, STT time and mic peak."""
        ep, self.ep = self.ep, None
        rule = self.end_rule or "stopped"
        stt_dt = getattr(self.stt, "last_dt", 0.0) if self.stt else 0.0
        if ep is None:
            log.info("turn (%s): ended by %s; request %d words, %.1fs audio, stt %.2fs, peak %.1f dBFS",
                     purpose, rule, len(heard.split()), len(self.utt) * F, stt_dt, self.peak_db)
            return
        score = "-" if ep.score is None else f"{ep.score:.2f}"
        log.info("turn (%s, %s pauses): ended by %s after a %.2fs pause; smart turn %s (all %s)%s; pauses talked "
                 "through: %d; request %d words, %d chars, %.1fs audio, stt %.2fs, peak %.1f dBFS%s",
                 purpose, ep.name, rule, ep.pause, score, ep.scores,
                 ", ends on a dangling word" if ep.dangling else "", ep.resumes,
                 len(heard.split()), len(heard), len(self.utt) * F, stt_dt, self.peak_db,
                 f"; joined to the {len(carry.split())} words before a pause" if carry else "")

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
        if self._reply_lang is None:
            self._reply_lang = guess_language(text, self.heard_language)
        self.mouth.say(text, self._reply_lang)   # (pinned per turn: loanwords never flip accents mid-reply)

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
                    self._answer(item[1], item[2], item[3] if len(item) > 3 else None)
                elif kind == "announce":
                    self._announce(item[1])
                elif kind == "job":
                    self._job_done(item[1])
                elif kind == "brain":
                    self._brain_turn()
            except Exception as e:
                log.exception("worker: %s", e)
                self._trouble(e)

    def _answer(self, text, reply, seq=None):
        with self.lock:
            if seq is not None and seq != self.turn_seq:
                return                          # (they went on talking: the longer request comes next)
            cancel = self.new_cancel()
            self.mode = "busy"
        self.mouth.spoken = []
        self._reply_lang = None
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
        if self.brain.working():
            # Background work is still running: wait quietly on wake-word-only idle so ambient room chatter
            # never triggers an unintended follow-up turn that cancels the running task.
            self.end_conversation(quiet=True)
            return
        time.sleep(0.2)                         # (the tail of its own voice)
        self.mic.drain()
        self.begin_capture("command", FOLLOW_UP_S, follow=True)

    def _announce(self, text):
        cancel = self.new_cancel()
        with self.lock:
            idle = self.mode == "idle"
            self.mode = "busy"
        if idle and self.cfg.get("duck", True):
            self.ducker.duck()
        self.mouth.spoken = []
        self._reply_lang = None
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
        self._reply_lang = None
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
        name = str(self.cfg.get("name") or "Jarvis")
        if (name, self.cfg.get("wake_threshold")) != (self.name, old.get("wake_threshold")):
            has_custom = custom_wake_path(name).is_file() and config.model_path("oww_mel").is_file() and config.model_path("oww_emb").is_file()
            if name.strip().lower() != "jarvis" and not has_custom and not (config.model_path("kws") / ".ok").exists():
                log.info("the name %r needs the keyword spotter's model: restarting to download it", name)
                os._exit(75)
            self.name = name
            self.jobs.name = name
            self.wake = self._make_wake()
            log.info("now answering to %r (%s)", name, type(self.wake).__name__)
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

    def _on_clip(self, tag, samples, rate):
        """The speaker started a clip, or ran dry: say so in the state file at once (it said "speaking" only at
        the next 2 s housekeeping), with the speech's loudness so the top strip's light can follow the voice."""
        self.speech = ({"t0": round(time.time(), 3), "hz": 20, "env": loudness(samples, rate, 20)}
                       if tag == "speech" else None)
        self._set_state()

    def _set_state(self, **extra):
        with self.lock:
            mode = self.mode
        state = {"idle": "idle", "capture": "listening",
                 "busy": "speaking" if self.speaker.busy() else "thinking"}[mode]
        doc = {"state": state, "mic": self.mic.source or extra.get("mic", "none"), "muted": self.muted,
               "no_key": self.no_key, "engine": self.brain.engine, "wake": type(self.wake).__name__,
               "models": "loaded" if self.heavy.is_set() else "loading" if self.loading else "unloaded",
               "heard": self.heard, "said": self.said, "jobs": self.jobs.summary(),
               "speech": self.speech if state == "speaking" else None,
               "level": self.level if state == "listening" else 0.0,
               "waiting": self.waiting if state == "listening" else None,
               "ts": time.time()}
        self.shown = (self.level, self.waiting)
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
                elif cmd == "reload_wake":
                    with self.lock:
                        self.wake = self._make_wake()
                    out = {"ok": True, "neural": getattr(self.wake, "is_neural", False),
                           "wake": type(self.wake).__name__}
                elif cmd == "status":
                    out = self._set_state()
                else:
                    out = {"error": f"unknown command {cmd!r}"}
            except Exception as e:
                out = {"error": str(e)}
            conn.sendall((json.dumps(out) + "\n").encode())
