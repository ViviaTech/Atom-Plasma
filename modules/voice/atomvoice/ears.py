"""Hearing: the wake word, whether someone is talking, whether they're done, and what they said. All local, on
the CPU (the GPU stays the game's).

    Wake   "hey Jarvis" (LiveKit's streaming wake word model, 80 ms steps)
    Spotter  any other name, said on its own (sherpa-onnx's keyword spotter on phones: no training)
    Vad    speech probability per 32 ms (Silero VAD)
    Turn   has the speaker finished their thought, or only paused? (Pipecat's Smart Turn v3, on the audio)
    Stt    streaming speech-to-text (NVIDIA Nemotron 3.5, 40 languages): it transcribes while you talk, so the
           text is ready a moment after you stop
"""
import logging
import re

import numpy as np
import onnxruntime as ort

from . import config
from .text import keyword_lines, words_after

log = logging.getLogger("atomvoice.ears")
RATE = 16000


def _options(threads=1):
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.log_severity_level = 3
    so.add_session_config_entry("session.intra_op.allow_spinning", "0")   # (idle threads sleep, not spin)
    so.add_session_config_entry("session.inter_op.allow_spinning", "0")
    return so


def _session(path, threads=1):
    return ort.InferenceSession(str(path), sess_options=_options(threads), providers=["CPUExecutionProvider"])


class Wake:
    def __init__(self, threshold=0.5):
        from livekit.wakeword import WakeWordModel
        self.model = WakeWordModel(models=[config.model_path("wake")], sess_options=_options(1))
        self.threshold = threshold

    def score(self, frame):
        return max(self.model.predict(frame).values(), default=0.0)

    def reset(self):
        self.model.reset()


class Spotter:
    """Any name as the wake word, no "hey" needed: sherpa-onnx's keyword spotter (a 3M-parameter streaming
    transducer on ARPAbet phones, ~3% of a core) listens for the name as its pronouncing dictionary says it, plus
    close variants and the Spanish and Portuguese ways to say it (text.keyword_lines). Same face as Wake: score()
    is 1 on a hit. sensitivity = the wake_threshold setting (0..1, higher = fewer false wakes)."""

    MODEL = "epoch-13-avg-2-chunk-8-left-64"           # (the 8-frame chunks: it hears the name sooner)
    PATHS = 6               # (beam width: at 4 the Spanish lines crowded out English ones, at 8 near-misses woke it)

    def __init__(self, name, sensitivity=0.5):
        import sherpa_onnx as so
        d = config.model_path("kws")
        wanted = {w.upper() for w in re.findall(r"[A-Za-z']+", name)}
        lexicon = {}
        with open(d / "en.phone", encoding="utf-8") as f:
            for line in f:                              # (126k words, read once at start, then freed)
                word, _, phones = line.strip().partition(" ")
                lexicon[word] = phones
        lines = keyword_lines(name, lexicon)
        del lexicon
        if not lines:
            raise ValueError(f"can't pronounce {name!r} for the keyword spotter: {sorted(wanted)}")
        config.RUNTIME.mkdir(parents=True, exist_ok=True)
        kw = config.RUNTIME / "wake-keywords.txt"
        kw.write_text("\n".join(lines) + "\n")
        m = self.MODEL
        self.k = so.KeywordSpotter(
            tokens=str(d / "tokens.txt"), encoder=str(d / f"encoder-{m}.int8.onnx"), decoder=str(d / f"decoder-{m}.onnx"),
            joiner=str(d / f"joiner-{m}.int8.onnx"), num_threads=1, keywords_file=str(kw), keywords_score=2.0,
            keywords_threshold=round(0.3 * min(max(float(sensitivity), 0.05), 1.0), 3), provider="cpu",
            max_active_paths=self.PATHS)
        self.threshold = 0.5
        self.stream = self.k.create_stream()
        log.info("listening for %r: %s", name, " | ".join(line.rsplit(" @", 1)[0] for line in lines))

    def score(self, frame):
        self.stream.accept_waveform(RATE, np.asarray(frame, np.float32))
        hit = False
        while self.k.is_ready(self.stream):
            self.k.decode_stream(self.stream)
            if self.k.get_result(self.stream):
                hit = True
                self.k.reset_stream(self.stream)
        return 1.0 if hit else 0.0

    def reset(self):
        self.stream = self.k.create_stream()


class Vad:
    WINDOW = 512                    # 32 ms

    def __init__(self):
        self.s = _session(config.model_path("vad"))
        self.reset()

    def reset(self):
        self.h = np.zeros((2, 1, 64), np.float32)
        self.c = np.zeros((2, 1, 64), np.float32)
        self.pending = np.zeros(0, np.float32)

    def prob(self, frame):
        """The highest speech probability among the 32 ms windows `frame` completes."""
        self.pending = np.concatenate([self.pending, frame])
        best = 0.0
        while len(self.pending) >= self.WINDOW:
            x, self.pending = self.pending[:self.WINDOW], self.pending[self.WINDOW:]
            p, self.h, self.c = self.s.run(None, {"x": x[None, :], "h": self.h, "c": self.c})
            best = max(best, float(p.reshape(-1)[0]))
        return best


# ---------------------------------------------------------------- Smart Turn: Whisper's log-mel features
def _hz_to_mel(f):                  # Slaney's scale (librosa / Whisper): linear to 1 kHz, log above
    f = np.asarray(f, np.float64)
    mel = f / (200.0 / 3)
    log_t = f >= 1000.0
    return np.where(log_t, 15.0 + np.log(np.maximum(f, 1e-10) / 1000.0) / (np.log(6.4) / 27.0), mel)


def _mel_to_hz(m):
    m = np.asarray(m, np.float64)
    f = m * (200.0 / 3)
    return np.where(m >= 15.0, 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0)), f)


def mel_filters(n_mels=80, n_fft=400, sr=RATE):
    freqs = np.linspace(0, sr / 2, n_fft // 2 + 1)
    pts = _mel_to_hz(np.linspace(_hz_to_mel(0.0), _hz_to_mel(sr / 2), n_mels + 2))
    fb = np.zeros((n_mels, len(freqs)))
    for i in range(n_mels):
        lo, mid, hi = pts[i], pts[i + 1], pts[i + 2]
        fb[i] = np.maximum(0, np.minimum((freqs - lo) / (mid - lo), (hi - freqs) / (hi - mid)))
        fb[i] *= 2.0 / (hi - lo)                            # Slaney norm
    return fb.astype(np.float32)


_FILTERS = None


def log_mel(audio, n_samples=8 * RATE):
    """Whisper's features for the last 8 s of `audio` (zero-padded in front), as Smart Turn was trained."""
    global _FILTERS
    if _FILTERS is None:
        _FILTERS = mel_filters()
    x = np.asarray(audio, np.float32)[-n_samples:]
    x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)            # do_normalize
    x = np.concatenate([np.zeros(n_samples - len(x), np.float32), x])
    n_fft, hop = 400, 160
    xp = np.pad(x, n_fft // 2, mode="reflect")              # center=True
    frames = np.lib.stride_tricks.sliding_window_view(xp, n_fft)[::hop]
    win = np.hanning(n_fft + 1)[:-1].astype(np.float32)     # periodic Hann
    spec = np.abs(np.fft.rfft(frames * win, axis=1)) ** 2
    spec = spec[:-1]                                         # Whisper drops the last frame
    mel = np.log10(np.maximum(_FILTERS @ spec.T, 1e-10))
    mel = np.maximum(mel, mel.max() - 8.0)
    return ((mel + 4.0) / 4.0).astype(np.float32)           # (80, 800)


class Turn:
    def __init__(self):
        self.s = _session(config.model_path("turn"), threads=2)

    def done_prob(self, audio):
        """How sure the model is that the speaker has finished (0..1)."""
        feats = log_mel(audio)[None]
        return float(np.asarray(self.s.run(None, {"input_features": feats})[0]).reshape(-1)[0])


class Stt:
    def __init__(self, language="auto", threads=4):
        import sherpa_onnx as so
        d = config.model_path("stt")
        self.rec = so.OnlineRecognizer.from_transducer(
            tokens=str(d / "tokens.txt"), encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"), num_threads=threads, sample_rate=RATE, feature_dim=128)
        self.language = language
        self.stream = None
        self.last = ([], [])            # the last final result's tokens and their times

    def begin(self, preroll=None):
        self.stream = self.rec.create_stream()
        self.stream.set_option("language", self.language)
        if preroll is not None and len(preroll):
            self.feed(preroll)

    def feed(self, audio):
        self.stream.accept_waveform(RATE, np.asarray(audio, np.float32))
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)

    def partial(self, after=None, name="Jarvis", named=False):
        """What it has heard so far (from `after` seconds into the stream, when given)."""
        if not self.stream:
            return ""
        if after is None:
            return self.rec.get_result(self.stream).strip()
        r = self.rec.get_result_all(self.stream)
        return words_after(r.tokens, r.timestamps, after, name, named=named)

    def finish(self):
        """The final transcript (feeds a little silence so the last chunk is decoded)."""
        if not self.stream:
            return ""
        self.feed(np.zeros(int(RATE * 0.66), np.float32))
        self.stream.input_finished()
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        r = self.rec.get_result_all(self.stream)
        self.last = (list(r.tokens), list(r.timestamps))
        self.stream = None
        return r.text.strip()

    def text_after(self, t, name="Jarvis", named=False):
        """The last transcript without the words that began before `t` seconds (the wake phrase)."""
        return words_after(*self.last, t, name, named=named)
