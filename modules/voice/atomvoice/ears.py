"""Hearing: the wake word, whether someone is talking, whether they're done, and what they said. All local, on
the CPU (the GPU stays the game's).

    Wake        "hey Jarvis" (LiveKit's streaming wake word model, 80 ms steps)
    CustomWake  any trained custom name (openWakeWord frozen embeddings + custom ONNX head, ~1.5 ms / 80 ms)
    Spotter     fallback for any untrained name (sherpa-onnx 3M phone keyword spotter)
    Vad         speech probability per 32 ms (Silero VAD)
    Turn        has the speaker finished their thought, or only paused? (Pipecat's Smart Turn v3, on the audio)
    Stt         offline speech-to-text (NVIDIA Parakeet TDT 0.6B v3 int8, 25 European languages including EN/ES/PT,
                SentencePiece hotword biasing, ~0.35 s per utterance on CPU, zero CPU burned while listening)
"""
import logging
import re
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

from . import config
from .text import keyword_lines, words_after

log = logging.getLogger("atomvoice.ears")
RATE = 16000
FRAME = 1280                        # 80 ms
OWW_OVERLAP = 480                   # 3 STFT hops: exact streaming/batch parity for melspectrogram.onnx
OWW_MEL_WIN = 76
OWW_EMB_WIN = 16

DEFAULT_HOTWORDS = (
    "Neutrino", "neutrino", "Zen", "Zen browser", "TV focus mode", "Atom",
    "YouTube", "Razer", "QuadCast", "Claude", "Sonnet", "Opus",
    "Bluetooth", "PipeWire", "KWin", "Spotify", "Discord",
)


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


def custom_wake_path(name):
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_") or "wake"
    return config.MODELS / "custom" / f"{slug}.onnx"


class Wake:
    is_neural = True
    latency_s = 0.25

    def __init__(self, threshold=0.5):
        from livekit.wakeword import WakeWordModel
        self.model = WakeWordModel(models=[config.model_path("wake")], sess_options=_options(1))
        self.threshold = float(threshold)
        self.last_raw = 0.0

    def score(self, frame):
        p = max(self.model.predict(frame).values(), default=0.0)
        self.last_raw = float(p)
        return self.last_raw

    def reset(self):
        self.model.reset()
        self.last_raw = 0.0


class CustomWake:
    """Custom neural wake-word classifier on openWakeWord frozen embeddings (~1.5 ms per 80 ms frame on CPU).
    Uses `patience` consecutive frames >= threshold to eliminate transient single-frame false wakes."""
    is_neural = True
    latency_s = 0.25

    def __init__(self, model_path, threshold=0.5, patience=2):
        self.mel = _session(config.model_path("oww_mel"), threads=1)
        self.emb = _session(config.model_path("oww_emb"), threads=1)
        self.head = _session(Path(model_path), threads=1)
        self.mel_in = self.mel.get_inputs()[0].name
        self.emb_in = self.emb.get_inputs()[0].name
        self.head_in = self.head.get_inputs()[0].name
        self.threshold = float(threshold)
        self.patience = max(1, int(patience))
        self.last_raw = 0.0
        self._hits = 0
        self.reset()
        log.info("loaded custom neural wake model %s (threshold=%.2f, patience=%d)",
                 Path(model_path).name, self.threshold, self.patience)

    def reset(self):
        self._raw = np.zeros(OWW_OVERLAP, np.float32)
        self._mel = np.zeros((0, 32), np.float32)
        self._emb = np.zeros((OWW_EMB_WIN, 96), np.float32)
        self._pending = np.zeros(0, np.float32)
        self._n_emb = 0
        self._hits = 0
        self.last_raw = 0.0

    def _step(self, chunk):
        x = np.clip(np.asarray(chunk, np.float32) * 32767.0, -32768.0, 32767.0)
        buf = np.concatenate([self._raw, x])
        self._raw = x[-OWW_OVERLAP:]
        spec = self.mel.run(None, {self.mel_in: buf[None, :]})[0].squeeze()
        if spec.ndim == 1:
            spec = spec[None, :]
        spec = (spec / 10.0 + 2.0).astype(np.float32)
        self._mel = np.concatenate([self._mel, spec], axis=0)
        if len(self._mel) > 120:
            self._mel = self._mel[-120:]
        if len(self._mel) < OWW_MEL_WIN:
            return 0.0
        win = self._mel[-OWW_MEL_WIN:][None, :, :, None]
        e = self.emb.run(None, {self.emb_in: win})[0].reshape(1, 96)
        self._emb = np.concatenate([self._emb[1:], e], axis=0)
        self._n_emb += 1
        if self._n_emb < OWW_EMB_WIN:
            return 0.0
        p = float(self.head.run(None, {self.head_in: self._emb[None]})[0].reshape(-1)[0])
        self.last_raw = p
        if p >= self.threshold:
            self._hits += 1
        else:
            self._hits = 0
        return p if self._hits >= self.patience else min(p, self.threshold - 1e-4)

    def score(self, frame):
        self._pending = np.concatenate([self._pending, np.asarray(frame, np.float32)])
        best = 0.0
        while len(self._pending) >= FRAME:
            chunk, self._pending = self._pending[:FRAME], self._pending[FRAME:]
            best = max(best, self._step(chunk))
        return best


class Spotter:
    """Fallback for any untrained name: sherpa-onnx's 3M phone keyword spotter (~3% of a core).
    For best accuracy on custom names, train a neural model with `atom-voice train-wake`."""
    is_neural = False
    latency_s = 0.70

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
        self.last_raw = 0.0
        self.stream = self.k.create_stream()
        log.info("listening for %r (phone spotter fallback): %s", name,
                 " | ".join(line.rsplit(" @", 1)[0] for line in lines))

    def score(self, frame):
        self.stream.accept_waveform(RATE, np.asarray(frame, np.float32))
        hit = False
        while self.k.is_ready(self.stream):
            self.k.decode_stream(self.stream)
            if self.k.get_result(self.stream):
                hit = True
                self.k.reset_stream(self.stream)
        self.last_raw = 1.0 if hit else 0.0
        return self.last_raw

    def reset(self):
        self.stream = self.k.create_stream()
        self.last_raw = 0.0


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


# ---------------------------------------------------------------- Offline STT: Parakeet-TDT-0.6b-v3-int8
def encode_hotwords(phrases, tokens_path):
    """Greedily segment phrases into SentencePiece tokens from `tokens_path` (for sherpa-onnx hotwords_file)."""
    vocab = {line.split()[0] for line in Path(tokens_path).read_text(encoding="utf-8").splitlines() if line.strip()}
    lines, seen = [], set()
    for phrase in phrases:
        out = []
        ok = True
        for word in str(phrase or "").split():
            s = "\u2581" + word
            i = 0
            while i < len(s):
                hit = None
                for j in range(len(s), i, -1):
                    if s[i:j] in vocab:
                        hit = s[i:j]
                        i = j
                        break
                if hit is None:
                    ok = False
                    break
                out.append(hit)
            if not ok:
                break
        line = " ".join(out)
        if ok and line and line not in seen:
            seen.add(line)
            lines.append(line)
    return lines


class Stt:
    """Offline multilingual STT (Parakeet TDT 0.6B v3 int8, 25 European languages including EN/ES/PT).
    Accumulates audio during capture (zero CPU burn while listening) and decodes the whole utterance once
    at end-of-turn (~0.35-0.6s on CPU) with SentencePiece hotword biasing."""

    def __init__(self, language="auto", threads=4, hotwords=None):
        import sherpa_onnx as so
        d = config.model_path("stt")
        tokens_path = d / "tokens.txt"
        phrases = list(DEFAULT_HOTWORDS) + list(hotwords or ())
        hw_lines = encode_hotwords(phrases, tokens_path)
        kw = dict(
            encoder=str(d / "encoder.int8.onnx"),
            decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"),
            tokens=str(tokens_path),
            num_threads=threads,
            provider="cpu",
            model_type="nemo_transducer",
        )
        if hw_lines:
            config.RUNTIME.mkdir(parents=True, exist_ok=True)
            hw_path = config.RUNTIME / "stt-hotwords.txt"
            hw_path.write_text("\n".join(hw_lines) + "\n", encoding="utf-8")
            kw.update(decoding_method="modified_beam_search", max_active_paths=4,
                      hotwords_file=str(hw_path), hotwords_score=1.5)
        self.rec = so.OfflineRecognizer.from_transducer(**kw)
        self.language = language
        self._buf = None
        self.last = ([], [])            # the last decoded result's tokens and timestamps
        self.last_dt = 0.0

    def begin(self, preroll=None):
        self._buf = []
        if preroll is not None and len(preroll):
            self._buf.append(np.asarray(preroll, np.float32))

    def feed(self, audio):
        if self._buf is not None:
            self._buf.append(np.asarray(audio, np.float32))

    def transcribe(self, audio):
        """Decode one complete float32 16 kHz utterance and store token timestamps in `self.last`."""
        x = np.asarray(audio, np.float32)
        if len(x) < 320:
            self.last = ([], [])
            self.last_dt = 0.0
            return ""
        t0 = time.monotonic()
        stream = self.rec.create_stream()
        stream.accept_waveform(RATE, x)
        self.rec.decode_stream(stream)
        r = stream.result
        self.last = (list(r.tokens), list(r.timestamps))
        self.last_dt = time.monotonic() - t0
        return r.text.strip()

    def partial(self, after=None, name="Jarvis", named=False):
        """Decode the audio buffered so far (used sparingly, only at pause boundaries)."""
        if not self._buf:
            return ""
        full = self.transcribe(np.concatenate(self._buf))
        if not full or after is None:
            return full
        return words_after(*self.last, after, name, named=named)

    def finish(self):
        """Decode the complete buffered utterance and clear the buffer."""
        if not self._buf:
            self._buf = None
            return ""
        audio = np.concatenate(self._buf)
        self._buf = None
        return self.transcribe(audio)

    def text_after(self, t, name="Jarvis", named=False):
        """The last transcript without the words that began before `t` seconds (the wake phrase)."""
        return words_after(*self.last, t, name, named=named)
