"""Speaking: local text-to-speech (sherpa-onnx, CPU) fed sentence by sentence, so the voice starts on the first
sentence while the model is still writing the rest.

    kokoro:<voice>     Kokoro 82M (fp32: on this CPU the int8 build runs slower), the most natural English
    supertonic:<sid>   Supertonic 3: quicker, 31 languages; sids 0-4 are female voices, 5-9 male
"""
import logging
import queue
import threading
import time

import numpy as np

from . import config
from .lexicon import Lexicon
from .norm import normalize

log = logging.getLogger("atomvoice.mouth")

KOKORO_SPEAKERS = ("af_alloy,af_aoede,af_bella,af_heart,af_jessica,af_kore,af_nicole,af_nova,af_river,af_sarah,"
                   "af_sky,am_adam,am_echo,am_eric,am_fenrir,am_liam,am_michael,am_onyx,am_puck,am_santa,bf_alice,"
                   "bf_emma,bf_isabella,bf_lily,bm_daniel,bm_fable,bm_george,bm_lewis").split(",")
SUPERTONIC_MALE = {"pt": 5, "es": 5, "en": 5}


def voice_for(spec, language):
    """The engine and voice to use: Kokoro's voices speak English only, so another language moves to a
    Supertonic voice of the same kind."""
    engine, _, v = str(spec or "kokoro:bm_george").partition(":")
    if engine == "kokoro" and language != "en":
        female = v[1:2] == "f"
        return "supertonic", 0 if female else 5
    if engine == "supertonic":
        try:
            return "supertonic", max(0, min(9, int(v)))
        except ValueError:
            return "supertonic", 5
    return "kokoro", v if v in KOKORO_SPEAKERS else "bm_george"


class Voice:
    def __init__(self, spec, language="en", threads=4):
        import sherpa_onnx as so
        self.so = so
        self.engine, self.voice = voice_for(spec, language)
        self.spec = spec
        self.language = language
        self.foreign = None            # Kokoro speaks only English: a Supertonic voice for the other languages
        self.threads = threads
        t = time.monotonic()
        if self.engine == "kokoro":
            d = config.model_path("kokoro")
            self.dialect = "gb" if self.voice.startswith("b") else "us"
            tokens = [line.rsplit(" ", 1)[0] for line in (d / "tokens.txt").read_text(encoding="utf-8").splitlines()]
            self.lex = Lexicon(d / f"lexicon-{self.dialect}-en.txt", config.DATA / f"lexicon-extra-{self.dialect}.txt",
                               tokens=[tok for tok in tokens if tok.strip()])
            self.lex.write_names()
            self.tts = self._kokoro()
            self.sid = KOKORO_SPEAKERS.index(self.voice)
        else:
            d = config.model_path("supertonic")
            cfg = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
                supertonic=so.OfflineTtsSupertonicModelConfig(
                    duration_predictor=str(d / "duration_predictor.int8.onnx"),
                    text_encoder=str(d / "text_encoder.int8.onnx"),
                    vector_estimator=str(d / "vector_estimator.int8.onnx"), vocoder=str(d / "vocoder.int8.onnx"),
                    tts_json=str(d / "tts.json"), unicode_indexer=str(d / "unicode_indexer.bin"),
                    voice_style=str(d / "voice.bin")),
                num_threads=threads))
            self.sid = int(self.voice)
            self.tts = so.OfflineTts(cfg)
        self.rate = self.tts.sample_rate
        log.info("voice %s:%s (%s) ready in %.1fs", self.engine, self.voice, language, time.monotonic() - t)

    def _kokoro(self):
        so, d = self.so, config.model_path("kokoro")
        lexicons = [d / f"lexicon-{self.dialect}-en.txt", self.lex.extra]
        return so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
            kokoro=so.OfflineTtsKokoroModelConfig(
                model=str(d / "model.onnx"), voices=str(d / "voices.bin"), tokens=str(d / "tokens.txt"),
                data_dir=str(d / "espeak-ng-data"), dict_dir=str(d / "dict"),
                lexicon=",".join(str(f) for f in lexicons if f.exists()),
                lang="en-gb" if self.dialect == "gb" else "en-us"),
            num_threads=self.threads), max_num_sentences=1))

    def render(self, text, language=None):
        """`text` as sound, in `language` (else the voice's own): the samples and their rate."""
        language = language or self.language
        if self.engine == "kokoro" and language != "en":
            if self.foreign is None:
                self.foreign = Voice(self.spec, language, self.threads)
            return self.foreign.render(text, language)
        return self.synth(text, language), self.rate

    def synth(self, text, language=None):
        language = language or self.language
        text = normalize(text, language)
        if self.engine == "kokoro":
            said = self.lex.prepare(text)               # (words it lacks: a stand-in it can say)
            if self.lex.save():                          # new words: reload once so they're said properly now
                t = time.monotonic()
                try:
                    self.tts = self._kokoro()
                    self.lex.reloaded()
                    said = text
                    log.info("learned new words in %.1fs", time.monotonic() - t)
                except Exception as e:
                    log.warning("couldn't reload the lexicon: %s", e)
            audio = self.tts.generate(said, sid=self.sid, speed=1.0)
        else:
            g = self.so.GenerationConfig()
            g.sid = self.sid
            g.num_steps = 6
            g.speed = 1.05
            g.extra["lang"] = language
            audio = self.tts.generate(text, g)
        x = np.asarray(audio.samples, np.float32)
        peak = float(np.abs(x).max()) if len(x) else 0.0
        return x * (0.85 / peak) if peak > 0.85 else x


class Mouth:
    """say() queues a sentence; a thread turns sentences into sound while earlier ones play."""

    def __init__(self, speaker, voice=None):
        self.speaker = speaker
        self.voice = voice           # None while unloaded: say() waits for the agent to load one
        self.q = queue.Queue()
        self.gen = 0                 # bumped by stop(): sound made for older text is dropped
        self.working = False
        self.spoken = []             # what was actually handed to the speaker this turn
        threading.Thread(target=self._run, name="mouth", daemon=True).start()

    def say(self, text, language=None):
        if text and text.strip():
            self.q.put((self.gen, text.strip(), language))

    def stop(self):
        self.gen += 1
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        self.speaker.stop()

    def busy(self):
        return self.working or not self.q.empty() or self.speaker.busy()

    def wait(self, poll=0.05):
        while self.busy():
            time.sleep(poll)

    def _run(self):
        while True:
            gen, text, language = self.q.get()
            if gen != self.gen:
                continue
            self.working = True
            try:
                for _ in range(300):             # (the voice is loading after a long idle)
                    if self.voice is not None or gen != self.gen:
                        break
                    time.sleep(0.05)
                voice = self.voice           # (one reference: the agent may unload it meanwhile)
                if voice is None or gen != self.gen:
                    continue
                x, rate = voice.render(text, language)
                if gen == self.gen and len(x):
                    self.spoken.append(text)
                    self.speaker.play(x, rate, tag="speech")
            except Exception as e:
                log.warning("TTS failed on %r: %s", text[:60], e)
            finally:
                self.working = False
