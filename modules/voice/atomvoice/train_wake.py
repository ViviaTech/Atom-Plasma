"""Train a custom neural wake-word classifier (.onnx) on openWakeWord's frozen speech embeddings.

Runs 100% locally (no cloud API):
1. Synthesizes multilingual positives (EN/ES/PT) across all local Kokoro + Supertonic voices (plus any real
   user recordings in ~/.local/share/atom-plasma/voice/wake-samples/<slug>/*.wav), heavily augmented for room
   reverb, distance/gain, pitch/speed, off-axis mic tilt, background noise, and continuous trailing speech.
2. Synthesizes matched-domain hard negatives (near-homophones + general EN/ES/PT speech) with the exact same
   TTS engines and augmentations so the classifier cannot shortcut on TTS acoustics and transfers cleanly to
   unseen human speakers.
3. Mixes in real-world negative embeddings (ACAV100M slice) with two-stage hard-negative mining.
4. Evaluates unseen-speaker recall, hard-negative rejection, and false positives per hour over the held-out
   10.7-hour real-world validation set, then exports a compact (~200 KB) ONNX model.

Feature extraction runs in the main voice venv (onnxruntime + sherpa-onnx); PyTorch training runs in the
lightweight trainer venv (~/.cache/rice/voice-trainer-venv) so the runtime venv stays lean.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort

from . import config, ears, mouth, text as vtext

RATE = 16000
FRAME = 1280                # 80 ms
OWW_OVERLAP = 480           # 3 STFT hops (exact parity with batch melspectrogram.onnx)
MEL_WIN = 76
EMB_WIN = 16                # 16 * 80 ms = 1.28 s acoustic window

ACAV_URL = ("https://huggingface.co/datasets/davidscripka/openwakeword_features/resolve/main/"
            "openwakeword_features_ACAV100M_2000_hrs_16bit.npy")
VAL_URL = ("https://huggingface.co/datasets/davidscripka/openwakeword_features/resolve/main/"
           "validation_set_features.npy")
TRAIN_CACHE = Path.home() / ".cache/rice/voice-wake-train"
TRAIN_VENV = Path.home() / ".cache/rice/voice-trainer-venv"


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_")
    return s or "wake"


def custom_model_path(name):
    return config.MODELS / "custom" / f"{slug(name)}.onnx"


def samples_dir(name):
    return config.DATA / "wake-samples" / slug(name)


def _resample(x, sr):
    x = np.asarray(x, np.float32)
    if int(sr) == RATE or len(x) == 0:
        return x
    n = max(1, int(round(len(x) * RATE / sr)))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def _load_wav(path):
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"unsupported sample width {sw} in {path}")
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return _resample(x, sr)


def _trim_silence(x, thresh=0.025, pad_s=0.06):
    if len(x) < 320:
        return x
    peak = float(np.max(np.abs(x)))
    if peak < 1e-5:
        return x
    win = 160
    n = len(x) // win
    rms = np.sqrt(np.mean(x[:n * win].reshape(n, win) ** 2, axis=1))
    active = np.where(rms >= thresh * peak)[0]
    if len(active) == 0:
        return x
    pad = int(RATE * pad_s)
    lo = max(0, int(active[0] * win) - pad)
    hi = min(len(x), int((active[-1] + 1) * win) + pad)
    return x[lo:hi]


# ---------------------------------------------------------------- synthetic room / mic / noise augmentation
def _pink_noise(n, rng):
    w = rng.normal(0.0, 1.0, n).astype(np.float32)
    f = np.fft.rfft(w)
    freqs = np.fft.rfftfreq(n, 1.0 / RATE)
    scale = 1.0 / np.maximum(freqs, 30.0) ** rng.uniform(0.35, 0.75)
    y = np.fft.irfft(f * scale, n=n).astype(np.float32)
    rms = float(np.sqrt(np.mean(y * y))) + 1e-8
    return y / rms


def _synthetic_rir(rng):
    """Cheap plausible room impulse response: direct spike + early reflections + decaying diffuse tail."""
    rt60 = float(rng.uniform(0.08, 0.48))
    n = int(RATE * min(0.45, rt60))
    rir = np.zeros(n, np.float32)
    rir[0] = 1.0
    for _ in range(int(rng.integers(3, 9))):
        idx = int(rng.integers(int(RATE * 0.005), min(n, int(RATE * 0.07))))
        rir[idx] += float(rng.uniform(0.12, 0.42)) * rng.choice([-1.0, 1.0])
    t = np.arange(n, dtype=np.float32) / RATE
    decay = np.exp(-6.9 * t / rt60)
    tail = rng.normal(0.0, 1.0, n).astype(np.float32) * decay * float(rng.uniform(0.06, 0.22))
    rir += tail
    rir /= float(np.sqrt(np.sum(rir * rir))) + 1e-8
    return rir


def _tilt(x, rng):
    """Random spectral tilt / mic angle filter (1st-order high/low shelf via FFT)."""
    f = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1.0 / RATE)
    slope = float(rng.uniform(-0.35, 0.25))          # negative = off-axis / distant warm roll-off
    gain = np.power(np.maximum(freqs / 1000.0, 0.05), slope)
    gain = np.clip(gain, 0.25, 2.5)
    if rng.random() < 0.35:                          # mild telephone / distance low-pass
        fc = float(rng.uniform(3200, 6800))
        gain *= 1.0 / np.sqrt(1.0 + (freqs / fc) ** 4)
    return np.fft.irfft(f * gain, n=len(x)).astype(np.float32)


def augment(x, rng, tail_pool=None, prefix_pool=None, is_positive=True, wake_end_in_x=None):
    """Apply speed/pitch warp, optional prefix/trailing speech, reverb, tilt, gain and background noise.
    When `wake_end_in_x` is provided (samples in `x` before warping), `x` is already a full continuous sentence
    containing the wake word followed by a command, so no trimming or tail splicing is applied."""
    continuous = wake_end_in_x is not None
    if not continuous:
        x = _trim_silence(x, pad_s=0.015)
    if len(x) < 400:
        return None
    # Speed / vocal-tract warp (resampling shifts pitch + tempo together)
    speed = float(rng.uniform(0.85, 1.18))
    n = max(400, int(round(len(x) / speed)))
    x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    warped_end = int(round(wake_end_in_x / speed)) if continuous else len(x)

    # Normalize speech segment before placing in canvas
    peak = float(np.max(np.abs(x)))
    if peak < 1e-5:
        return None
    x = x / peak * float(rng.uniform(0.45, 0.95))

    # Ensure wake_end_sample >= 33,000 (~2.06s) so a full 16-embedding window (1.96s) ends squarely on the wake word
    min_pre = max(1.45, 2.10 - warped_end / RATE)
    pre_s = float(rng.uniform(min_pre, min_pre + 0.45))
    post_s = float(rng.uniform(0.45, 0.85))
    pre = np.zeros(int(RATE * pre_s), np.float32)
    post = np.zeros(int(RATE * post_s), np.float32)

    # For 25% of isolated positives, splice a short conversational lead-in ("yeah", "oye", "olá", ...) right before
    if is_positive and not continuous and prefix_pool and rng.random() < 0.25:
        pref = prefix_pool[int(rng.integers(0, len(prefix_pool)))]
        p_peak = float(np.max(np.abs(pref))) + 1e-6
        pref = pref / p_peak * float(rng.uniform(0.35, 0.85))
        pgap = int(RATE * rng.uniform(0.0, 0.14))
        p_end = len(pre) - pgap
        p_start = max(0, p_end - len(pref))
        if p_end > p_start:
            pre[p_start:p_end] += pref[-(p_end - p_start):]

    wake_end_sample = len(pre) + warped_end

    # For 55% of isolated positives, splice natural command continuation tightly after (including zero-pause!)
    if is_positive and not continuous and tail_pool and rng.random() < 0.55:
        tail = tail_pool[int(rng.integers(0, len(tail_pool)))]
        t_peak = float(np.max(np.abs(tail))) + 1e-6
        tail = tail / t_peak * float(rng.uniform(0.35, 0.85))
        tail = tail[:int(RATE * 0.90)]
        gap_s = float(rng.uniform(-0.02, 0.22))
        if gap_s < 0:
            ov = min(int(RATE * (-gap_s)), len(x) // 4, len(tail) // 4)
            if ov > 16:
                fade = np.linspace(1.0, 0.0, ov, dtype=np.float32)
                x = x.copy()
                x[-ov:] = x[-ov:] * fade + tail[:ov] * (1.0 - fade)
                post = np.concatenate([tail[ov:], np.zeros(int(RATE * 0.30), np.float32)])
            else:
                post = np.concatenate([tail, np.zeros(int(RATE * 0.30), np.float32)])
        else:
            gap = np.zeros(int(RATE * gap_s), np.float32)
            post = np.concatenate([gap, tail, np.zeros(int(RATE * 0.30), np.float32)])

    y = np.concatenate([pre, x, post])

    if rng.random() < 0.65:
        rir = _synthetic_rir(rng)
        y = np.convolve(y, rir, mode="full")[:len(y)].astype(np.float32)
    if rng.random() < 0.60:
        y = _tilt(y, rng)

    # Overall distance / loudness gain (-24 dB to -1 dB)
    db = float(rng.uniform(-24.0, -1.0))
    y = y * (10.0 ** (db / 20.0))

    # Background noise at SNR 5..28 dB
    if rng.random() < 0.85:
        lo_s = max(0, wake_end_sample - int(RATE * 0.8))
        hi_s = min(len(y), wake_end_sample)
        sig_rms = float(np.sqrt(np.mean(y[lo_s:hi_s] ** 2))) + 1e-6
        snr_db = float(rng.uniform(5.0, 28.0))
        noise_rms = sig_rms / (10.0 ** (snr_db / 20.0))
        noise = _pink_noise(len(y), rng) * noise_rms
        y = y + noise

    y = np.clip(y, -1.0, 1.0).astype(np.float32)
    return y, wake_end_sample


# ---------------------------------------------------------------- OWW frozen embedding extractor
class Embedder:
    """Batch openWakeWord feature extractor matching streaming OwwWake bit-for-bit."""

    def __init__(self, mel_path, emb_path, threads=4):
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.log_severity_level = 3
        self.mel = ort.InferenceSession(str(mel_path), sess_options=so, providers=["CPUExecutionProvider"])
        self.emb = ort.InferenceSession(str(emb_path), sess_options=so, providers=["CPUExecutionProvider"])
        self.mel_in = self.mel.get_inputs()[0].name
        self.emb_in = self.emb.get_inputs()[0].name

    def embeddings(self, audio_f32):
        x = np.clip(np.asarray(audio_f32, np.float32) * 32767.0, -32768.0, 32767.0)
        spec = self.mel.run(None, {self.mel_in: x[None, :]})[0].squeeze()
        if spec.ndim != 2 or len(spec) < MEL_WIN:
            return np.zeros((0, 96), np.float32)
        spec = (spec / 10.0 + 2.0).astype(np.float32)
        wins = np.stack([spec[i:i + MEL_WIN] for i in range(0, len(spec) - MEL_WIN + 1, 8)], axis=0)
        wins = wins[:, :, :, None]
        out = self.emb.run(None, {self.emb_in: wins})[0]
        return out.reshape(-1, 96).astype(np.float32)


def _positive_windows(embs, wake_end_sample):
    """Extract aligned (16, 96) windows ending around the wake word's end (-1..+2 frames = 320 ms),
    so `patience=2` fires cleanly across multiple consecutive 80 ms frames."""
    # Mel frame i starts at 160*i; embedding k uses mel [8*k .. 8*k+76], ending at sample (8*k + 76)*160 = 12160 + 1280*k
    end_idx = int(round((wake_end_sample - 12160) / 1280.0))
    # Window [j .. j+16] ends at embedding index j+15 -> align j+15 with end_idx-1..end_idx+2
    center_j = end_idx - 15
    wins = []
    for dj in (-1, 0, 1, 2):
        j = center_j + dj
        if 0 <= j and j + EMB_WIN <= len(embs):
            wins.append(embs[j:j + EMB_WIN])
    return wins


def _negative_windows(embs, max_per_clip=4, rng=None):
    n = len(embs) - EMB_WIN + 1
    if n <= 0:
        return []
    idxs = np.linspace(0, n - 1, min(n, max_per_clip), dtype=int)
    if rng is not None and n > max_per_clip:
        idxs = rng.choice(n, size=max_per_clip, replace=False)
    return [embs[int(j):int(j) + EMB_WIN] for j in idxs]


# ---------------------------------------------------------------- phrase banks
def positive_phrases(name):
    n = name.strip()
    low = n.lower()
    en = [
        f"{n}.", f"{n}!", f"{n}?",
        f"Hey {n}.", f"Hey, {n}.", f"Okay {n}.",
    ]
    es = [
        f"{n}.", f"{n}!", f"Oye {n}.", f"Hola {n}.", f"Ey {n}.",
    ]
    pt = [
        f"{n}.", f"{n}!", f"Olá {n}.", f"Ó {n}.", f"Oi {n}.",
    ]
    if low == "neutrino":
        en += ["Nutrino.", "Hey Nutrino."]
        es += ["Neutrina.", "Oye Neutrino!"]
        pt += ["Neutrinu.", "Olá Neutrino!"]
    return {"en": en, "es": es, "pt": pt}


def continuous_phrases(name):
    """Full continuous EN/ES/PT sentences so the classifier learns real non-final prosody and zero-pause
    coarticulation into the command that immediately follows the wake word."""
    n = name.strip()
    return {
        "en": [
            f"Hey {n}, turn on the lights.",
            f"{n}, open the browser on the TV.",
            f"Yeah, hey {n}, close that window and mute.",
            f"{n}, lower the volume please.",
            f"Okay {n}, what time is it right now?",
        ],
        "es": [
            f"Oye {n}, baja el brillo de las pantallas.",
            f"Hola {n}, apaga las luces del teclado.",
            f"{n}, abre el navegador en la tele.",
            f"Ey {n}, sube el volumen por favor.",
            f"{n}, dime qué hora es ahora.",
            f"Bueno, oye {n}, pon música tranquila.",
        ],
        "pt": [
            f"Olá {n}, abre o navegador no ecrã principal.",
            f"{n}, desliga as luzes e baixa o volume.",
            f"Ó {n}, fecha essa janela por favor.",
            f"Oi {n}, aumenta o brilho do monitor.",
            f"{n}, diz-me que horas são agora.",
            f"Olha {n}, mete isto em ecrã inteiro.",
        ],
    }


PREFIX_SNIPPETS = {
    "en": ["yeah", "wait", "actually", "um", "so"],
    "es": ["bueno", "oye", "entonces", "a ver", "espera"],
    "pt": ["olha", "então", "espera", "pronto", "ora"],
}


def _find_wake_end(stt, audio, name):
    """Return the sample index where `name` ends inside a clean continuous sentence, or None if not aligned."""
    if stt is None or len(audio) < 3200:
        return None
    stt.transcribe(audio)
    toks, ts = stt.last
    words = []
    for tok, t in zip(toks, ts):
        if tok.startswith(" ") or not words:
            words.append([t, t, tok.strip()])
        else:
            words[-1][1] = t
            words[-1][2] += tok
    if not words:
        return None
    span = vtext.name_span(" ".join(w[2] for w in words), name)
    if not span:
        return None
    last_t = words[span[1] - 1][1]
    if span[1] < len(words):
        next_t = words[span[1]][0]
        end_t = min(next_t, last_t + 0.18) if next_t > last_t else last_t + 0.14
    else:
        end_t = last_t + 0.16
    end_s = int(round(end_t * RATE))
    return end_s if 3200 <= end_s <= len(audio) else None


TAIL_SNIPPETS = {
    "en": ["open YouTube", "turn on TV focus mode", "close that tab", "what time is it", "mute the speakers",
           "put it in full screen", "lower the volume", "move Zen to the TV"],
    "es": ["baja el brillo", "abre YouTube", "apaga las luces", "qué hora es", "pon música", "cierra eso"],
    "pt": ["abre o navegador", "desliga as luzes", "que horas são", "baixa o volume", "põe no ecrã principal"],
}

HARD_NEGATIVES = {
    "en": [
        "no trino", "No, Dino.", "No, Dino, I don't think so.", "neutral", "neutral mode", "neutron",
        "neutron star", "nutria", "nutrition", "nutrition facts", "nutritious", "nutrients",
        "new tree", "new train", "new trio", "knew three", "new thing", "not really", "no clue",
        "burrito", "dorito", "mosquito", "casino", "cappuccino", "Latino", "Valentino", "Filipino",
        "Hey Marco, can you pass me the charger?", "Hey Siri, what's the weather?", "Hey Jarvis, stop.",
        "Okay Google, set a timer.", "Alexa, play music.", "Hey guys, open the door.",
        "I was reading about physics yesterday.", "And then she told me she would come tomorrow.",
        "Can you pass the salt please?", "That's a really good movie, let's watch it.",
        "Turn off the lights when you leave.", "Open the browser on the left monitor.",
        "Close that reaction video right now.", "Put it in full screen and press play.",
        "Deactivate TV focus mode.", "What is the GPU temperature today?",
    ],
    "es": [
        "no trino", "nuestro", "nuestra", "nosotros", "nosotros no tiramos nada", "neutro", "el neutro",
        "neutral", "nutrición", "la nutrición es importante", "vecino", "camino", "destino", "marino",
        "sobrino", "padrino", "pepino", "molino", "comino", "divino", "fino", "vino", "chino", "niño",
        "Oye Ana, ¿puedes pasarme el cargador?", "Hola chicos, ¿qué tal?", "Entonces le dije que no.",
        "No, yo creo que no está ahí.", "Porque son dos modelos diferentes.", "Baja el brillo de las pantallas.",
        "Apaga las luces del teclado.", "Pon el tráiler oficial de la película.", "Ya está funcionando bien.",
    ],
    "pt": [
        "no treino", "o nosso treino começa às oito", "no treino de hoje corri muito", "neutro",
        "o neutro fica no meio", "nutrição", "a nutrição é importante", "menino", "menina", "pequenino",
        "caminho", "vizinho", "sobrinho", "carinho", "vinho", "ninho", "pinho", "tino", "destino",
        "Olá João, podes passar-me o carregador?", "Então eu disse-lhe que não podia ir amanhã.",
        "Pois, foi um dia muito longo.", "Abre o navegador no ecrã principal.", "Desliga a música por favor.",
    ],
}


# ---------------------------------------------------------------- ensure datasets & trainer venv
def ensure_oww_backbones():
    """Ensure melspectrogram.onnx and embedding_model.onnx are downloaded into config.MODELS."""
    spec = json.loads((config.MODULE / "models.json").read_text())
    paths = {}
    for key in ("oww_mel", "oww_emb"):
        s = spec[key]
        dst = config.MODELS / s["file"]
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            print(f"Downloading {s['file']}...", flush=True)
            tmp = dst.with_suffix(".part")
            urllib.request.urlretrieve(s["url"], tmp)
            if hashlib.sha256(tmp.read_bytes()).hexdigest() != s["sha256"]:
                tmp.unlink()
                raise SystemExit(f"{s['url']}: checksum mismatch")
            tmp.rename(dst)
        paths[key] = dst
    return paths["oww_mel"], paths["oww_emb"]


def ensure_real_negatives(acav_count=250000):
    TRAIN_CACHE.mkdir(parents=True, exist_ok=True)
    acav = TRAIN_CACHE / f"acav_{acav_count}.npy"
    val = TRAIN_CACHE / "validation_set_features.npy"
    if not acav.exists():
        print(f"Fetching {acav_count} ACAV100M negative windows (~{acav_count*3072>>20} MB)...", flush=True)
        nbytes = acav_count * 16 * 96 * 2
        req = urllib.request.Request(ACAV_URL, headers={"Range": f"bytes=128-{128 + nbytes - 1}",
                                                        "User-Agent": "atom-voice"})
        with urllib.request.urlopen(req, timeout=240) as r:
            buf = r.read()
        np.save(acav, np.frombuffer(buf, dtype="<f2").reshape(acav_count, 16, 96))
    if not val.exists():
        print("Fetching 10.7h held-out validation features (~176 MB)...", flush=True)
        req = urllib.request.Request(VAL_URL, headers={"User-Agent": "atom-voice"})
        with urllib.request.urlopen(req, timeout=240) as r, open(val, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
    return acav, val


def ensure_trainer_venv():
    py = TRAIN_VENV / "bin/python"
    if py.exists():
        r = subprocess.run([str(py), "-c", "import torch, onnx, onnxruntime"], capture_output=True)
        if r.returncode == 0:
            return py
    print(f"Setting up trainer venv at {TRAIN_VENV}...", flush=True)
    subprocess.run([sys.executable, "-m", "venv", str(TRAIN_VENV)], check=True)
    pip = [str(py), "-m", "pip", "--disable-pip-version-check", "-q"]
    subprocess.run(pip + ["install", "--upgrade", "pip"], check=True)
    subprocess.run(pip + ["install", "torch", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
    subprocess.run(pip + ["install", "onnx", "onnxscript", "onnxruntime", "numpy"], check=True)
    return py


# ---------------------------------------------------------------- dataset generation (runs in voice venv)
def build_features(name, out_dir, aug_per_pos=4, aug_per_neg=2, seed=42):
    """Synthesize EN/ES/PT positives + matched-domain hard negatives, augment, and extract OWW embeddings.
    Holds out unseen voices (2 Kokoro + 2 Supertonic) cleanly for honest generalization validation."""
    t0 = time.monotonic()
    rng = np.random.default_rng(seed)
    mel_p, emb_p = ensure_oww_backbones()
    embedder = Embedder(mel_p, emb_p, threads=4)

    # Hold out 4 completely unseen voices (1 UK male, 1 US female, 1 Supertonic male, 1 Supertonic female)
    val_kokoro = {"bm_george", "af_heart"}
    val_super = {7, 2}

    phrases = positive_phrases(name)
    cont_phrases = continuous_phrases(name)
    pos_train, pos_val = [], []
    neg_train, neg_val = [], []
    tail_pool, prefix_pool = [], []

    stt = None
    if (config.model_path("stt") / ".ok").exists():
        print("Loading Parakeet STT for continuous-sentence wake alignment...", flush=True)
        stt = ears.Stt(language="auto", hotwords=[name])

    print("Synthesizing Supertonic EN/ES/PT voices (0..9)...", flush=True)
    # Render trailing continuation & lead-in snippets first (tightly trimmed for zero-pause coarticulation)
    v_tail_m = mouth.Voice("supertonic:5", "en", threads=4)
    v_tail_f = mouth.Voice("supertonic:0", "en", threads=4)
    for lang, items in TAIL_SNIPPETS.items():
        for i, txt in enumerate(items):
            x, sr = (v_tail_m if i % 2 == 0 else v_tail_f).render(txt, lang)
            tail_pool.append(_trim_silence(_resample(x, sr), pad_s=0.015))
    for lang, items in PREFIX_SNIPPETS.items():
        for i, txt in enumerate(items):
            x, sr = (v_tail_m if i % 2 == 0 else v_tail_f).render(txt, lang)
            prefix_pool.append(_trim_silence(_resample(x, sr), pad_s=0.015))

    # Reuse one loaded Supertonic TTS object and vary sid (much faster than reloading 10 times!)
    st_voice = v_tail_m
    aligned_cont = 0
    for sid in range(10):
        st_voice.sid = sid
        is_val = sid in val_super
        for lang in ("en", "es", "pt"):
            # Balance EN vs ES/PT (Kokoro adds English diversity later, so ES/PT get extra Supertonic reps)
            lang_reps = aug_per_pos if lang == "en" else aug_per_pos + 2
            for txt in phrases[lang]:
                x, sr = st_voice.render(txt, lang)
                base = _resample(x, sr)
                reps = 3 if is_val else lang_reps
                for _ in range(reps):
                    res = augment(base, rng, tail_pool=tail_pool, prefix_pool=prefix_pool, is_positive=True)
                    if res is None:
                        continue
                    y, end_s = res
                    wins = _positive_windows(embedder.embeddings(y), end_s)
                    (pos_val if is_val else pos_train).extend(wins)
            # Real continuous sentences with non-final prosody + immediate verb coarticulation
            if stt is not None:
                c_reps = 2 if is_val else (3 if lang == "en" else 4)
                for txt in cont_phrases[lang]:
                    x, sr = st_voice.render(txt, lang)
                    base = _resample(x, sr)
                    end_in_x = _find_wake_end(stt, base, name)
                    if end_in_x is None:
                        continue
                    aligned_cont += 1
                    for _ in range(c_reps):
                        res = augment(base, rng, is_positive=True, wake_end_in_x=end_in_x)
                        if res is None:
                            continue
                        y, end_s = res
                        wins = _positive_windows(embedder.embeddings(y), end_s)
                        (pos_val if is_val else pos_train).extend(wins)
            # Hard negatives across all 3 languages (subset per voice so synthesis stays fast)
            negs = HARD_NEGATIVES[lang]
            pick = negs[:16] if is_val else [negs[i] for i in rng.choice(len(negs), size=min(len(negs), 10), replace=False)]
            for txt in pick:
                x, sr = st_voice.render(txt, lang)
                base = _resample(x, sr)
                for _ in range(1 if is_val else aug_per_neg):
                    res = augment(base, rng, is_positive=False)
                    if res is None:
                        continue
                    y, _ = res
                    wins = _negative_windows(embedder.embeddings(y), max_per_clip=3, rng=rng)
                    (neg_val if is_val else neg_train).extend(wins)
        print(f"  supertonic sid={sid} done ({len(pos_train)} pos_tr, {len(neg_train)} neg_tr, "
              f"cont_aligned={aligned_cont})", flush=True)

    # Kokoro EN voices (US + GB) for massive speaker diversity in English
    if (config.model_path("kokoro") / ".ok").exists():
        print("Synthesizing Kokoro EN voices (28 speakers)...", flush=True)
        for dialect, prefix in (("us", ("af_", "am_")), ("gb", ("bf_", "bm_"))):
            speakers = [s for s in mouth.KOKORO_SPEAKERS if s.startswith(prefix)]
            kv = mouth.Voice(f"kokoro:{speakers[0]}", "en", threads=4)
            for idx_s, spk in enumerate(speakers):
                kv.sid = mouth.KOKORO_SPEAKERS.index(spk)
                is_val = spk in val_kokoro
                for txt in phrases["en"][:6]:
                    x, sr = kv.render(txt, "en")
                    base = _resample(x, sr)
                    reps = 2 if is_val else max(2, aug_per_pos - 2)
                    for _ in range(reps):
                        res = augment(base, rng, tail_pool=tail_pool, prefix_pool=prefix_pool, is_positive=True)
                        if res is None:
                            continue
                        y, end_s = res
                        wins = _positive_windows(embedder.embeddings(y), end_s)
                        (pos_val if is_val else pos_train).extend(wins)
                if stt is not None and (is_val or idx_s % 2 == 0):
                    for txt in cont_phrases["en"][:3]:
                        x, sr = kv.render(txt, "en")
                        base = _resample(x, sr)
                        end_in_x = _find_wake_end(stt, base, name)
                        if end_in_x is None:
                            continue
                        aligned_cont += 1
                        for _ in range(2):
                            res = augment(base, rng, is_positive=True, wake_end_in_x=end_in_x)
                            if res is None:
                                continue
                            y, end_s = res
                            wins = _positive_windows(embedder.embeddings(y), end_s)
                            (pos_val if is_val else pos_train).extend(wins)
                negs = HARD_NEGATIVES["en"]
                pick = negs[:14] if is_val else [negs[i] for i in rng.choice(len(negs), size=8, replace=False)]
                for txt in pick:
                    x, sr = kv.render(txt, "en")
                    base = _resample(x, sr)
                    res = augment(base, rng, is_positive=False)
                    if res is None:
                        continue
                    y, _ = res
                    wins = _negative_windows(embedder.embeddings(y), max_per_clip=2, rng=rng)
                    (neg_val if is_val else neg_train).extend(wins)
            print(f"  kokoro {dialect} done ({len(pos_train)} pos_tr, {len(neg_train)} neg_tr)", flush=True)
        print(f"  kokoro done ({len(pos_train)} pos_tr, {len(neg_train)} neg_tr)", flush=True)

    # Real user recordings (if enrolled via `atom-voice enroll`) — weighted heavily!
    sdir = samples_dir(name)
    real_files = sorted(sdir.glob("*.wav")) if sdir.is_dir() else []
    if real_files:
        print(f"Adding {len(real_files)} real user recordings from {sdir}...", flush=True)
        for p in real_files:
            base = _load_wav(p)
            for _ in range(24):
                res = augment(base, rng, tail_pool=tail_pool, prefix_pool=prefix_pool, is_positive=True)
                if res is None:
                    continue
                y, end_s = res
                pos_train.extend(_positive_windows(embedder.embeddings(y), end_s))

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(out_dir / "pos_train.npy", np.asarray(pos_train, np.float32))
    np.save(out_dir / "pos_val.npy", np.asarray(pos_val, np.float32))
    np.save(out_dir / "neg_syn_train.npy", np.asarray(neg_train, np.float32))
    np.save(out_dir / "neg_syn_val.npy", np.asarray(neg_val, np.float32))
    print(f"Feature extraction finished in {time.monotonic() - t0:.1f}s: "
          f"pos_tr={len(pos_train)}, pos_val={len(pos_val)}, "
          f"neg_syn_tr={len(neg_train)}, neg_syn_val={len(neg_val)}", flush=True)


# ---------------------------------------------------------------- PyTorch trainer script (run in trainer venv)
_TRAIN_PY = r'''
import json, sys, time
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
import onnxruntime as ort

feat_dir, acav_path, val_path, out_onnx = [Path(p) for p in sys.argv[1:5]]
torch.set_num_threads(min(12, max(4, torch.get_num_threads())))
torch.manual_seed(42)
np.random.seed(42)

pos_tr = np.load(feat_dir / "pos_train.npy").astype(np.float32)
pos_va = np.load(feat_dir / "pos_val.npy").astype(np.float32)
neg_syn_tr = np.load(feat_dir / "neg_syn_train.npy").astype(np.float32)
neg_syn_va = np.load(feat_dir / "neg_syn_val.npy").astype(np.float32)
acav = np.load(acav_path, mmap_mode="r")                   # (100000, 16, 96) float16
val_stream = np.load(val_path).astype(np.float32)          # (481345, 96) ~10.7h continuous audio

print(f"Loaded: pos_tr={pos_tr.shape}, pos_va={pos_va.shape}, neg_syn_tr={neg_syn_tr.shape}, "
      f"neg_syn_va={neg_syn_va.shape}, acav={acav.shape}, val_stream={val_stream.shape}", flush=True)


class WakeNet(nn.Module):
    """Position-preserving temporal MLP on openWakeWord (B, 16, 96) embeddings (same family as openWakeWord's
    official classifiers): enforces the strict syllable order of the wake phrase instead of global pooling,
    crushing false positives on partial/similar syllables."""
    def __init__(self, steps=16, d_in=96, hidden=128):
        super().__init__()
        self.net = nn.Sequential(
            nn.Flatten(),
            nn.LayerNorm(steps * d_in),
            nn.Dropout(0.30),
            nn.Linear(steps * d_in, hidden),
            nn.LayerNorm(hidden),
            nn.GELU(),
            nn.Dropout(0.35),
            nn.Linear(hidden, hidden // 2),
            nn.LayerNorm(hidden // 2),
            nn.GELU(),
            nn.Dropout(0.25),
            nn.Linear(hidden // 2, 1),
        )

    def forward(self, x):
        return torch.sigmoid(self.net(x))


def weighted_bce(probs, targets, neg_weight=15.0):
    p = probs.clamp(1e-6, 1.0 - 1e-6)
    # Mild label smoothing on positives (0.97) prevents logit blow-up and improves unseen-speaker calibration
    y = torch.where(targets > 0.5, torch.full_like(targets, 0.97), torch.zeros_like(targets))
    bce = -(y * torch.log(p) + (1.0 - y) * torch.log(1.0 - p))
    w = torch.where(targets > 0.5, torch.ones_like(targets), torch.full_like(targets, neg_weight))
    return (w * bce).mean()


def eval_stream(model, stream_np, thresh=0.5, patience=2, cooldown=20):
    """Exact streaming evaluation over 10.7h of continuous real-world embeddings."""
    model.eval()
    N = len(stream_np) - 16 + 1
    s0, s1 = stream_np.strides
    windows = np.lib.stride_tricks.as_strided(stream_np, shape=(N, 16, 96), strides=(s0, s0, s1))
    scores = np.empty(N, dtype=np.float32)
    bs = 8192
    with torch.no_grad():
        for i in range(0, N, bs):
            bx = torch.from_numpy(np.array(windows[i:i+bs], dtype=np.float32))
            scores[i:i+bs] = model(bx).reshape(-1).numpy()
    triggers, run, cool = 0, 0, 0
    for sc in scores:
        if cool > 0:
            cool -= 1
            run = 0
            continue
        if sc >= thresh:
            run += 1
            if run >= patience:
                triggers += 1
                run = 0
                cool = cooldown
        else:
            run = 0
    hours = len(stream_np) * 0.08 / 3600.0
    return triggers, triggers / hours, float(np.max(scores)), float(np.percentile(scores, 99.99))


def mine_hard_acav(model, acav_mm, k=20000):
    model.eval()
    N = len(acav_mm)
    scores = np.empty(N, dtype=np.float32)
    bs = 8192
    with torch.no_grad():
        for i in range(0, N, bs):
            bx = torch.from_numpy(np.array(acav_mm[i:i+bs], dtype=np.float32))
            scores[i:i+bs] = model(bx).reshape(-1).numpy()
    idx = np.argpartition(scores, -k)[-k:]
    return np.array(acav_mm[idx], dtype=np.float32), float(scores[idx].min()), float(scores.max())


model = WakeNet()
opt = torch.optim.AdamW(model.parameters(), lr=1.2e-3, weight_decay=2e-2)
rng = np.random.default_rng(42)
hard_acav = None

# 3-stage progressive negative weighting + hard-negative mining over 88 hours of ACAV100M real-world audio
EPOCHS = 30
STEPS_PER_EPOCH = 200
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS, eta_min=5e-5)

best_state, best_metric = None, -1e9
t0 = time.monotonic()
for epoch in range(1, EPOCHS + 1):
    if epoch in (7, 13, 19, 25):
        hard_acav, hmin, hmax = mine_hard_acav(model, acav, k=20000)
        print(f"  [epoch {epoch}] mined 20k hard ACAV negatives (score range {hmin:.3f}..{hmax:.3f})", flush=True)
    neg_w = 8.0 if epoch <= 6 else (20.0 if epoch <= 18 else 35.0)
    model.train()
    losses = []
    for _ in range(STEPS_PER_EPOCH):
        # 1:15 pos:neg batch (32 pos + 96 syn hard neg + 288 random ACAV + 96 mined hard ACAV = 512)
        p_idx = rng.integers(0, len(pos_tr), size=32)
        ns_idx = rng.integers(0, len(neg_syn_tr), size=96)
        a_n = 288 if hard_acav is not None else 384
        a_idx = rng.integers(0, len(acav), size=a_n)
        parts = [
            pos_tr[p_idx],
            neg_syn_tr[ns_idx],
            np.array(acav[a_idx], dtype=np.float32),
        ]
        if hard_acav is not None:
            h_idx = rng.integers(0, len(hard_acav), size=96)
            parts.append(hard_acav[h_idx])
        xb = np.concatenate(parts, axis=0)
        # Gaussian embedding jitter + random frame drop for real-human generalization
        xb = xb + rng.normal(0.0, 0.06, xb.shape).astype(np.float32)
        yb = np.zeros((len(xb), 1), dtype=np.float32)
        yb[:32] = 1.0
        opt.zero_grad()
        out = model(torch.from_numpy(xb))
        loss = weighted_bce(out, torch.from_numpy(yb), neg_weight=neg_w)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 2.0)
        opt.step()
        losses.append(float(loss.item()))
    sched.step()

    if epoch in (6, 12, 18, 24, 30):
        model.eval()
        with torch.no_grad():
            p_sc = model(torch.from_numpy(pos_va)).reshape(-1).numpy()
            n_sc = model(torch.from_numpy(neg_syn_va)).reshape(-1).numpy()
        rec50 = float(np.mean(p_sc >= 0.5))
        syn_fp = float(np.mean(n_sc >= 0.5))
        trigs, fph, vmax, p9999 = eval_stream(model, val_stream, thresh=0.5, patience=2)
        # Strongly reward ultra-low FP/hr (<0.5/hr) while keeping high unseen-speaker recall
        score_metric = rec50 - 0.50 * fph - 2.0 * syn_fp
        print(f"epoch {epoch:2d} ({time.monotonic()-t0:4.1f}s) w={neg_w:4.1f} loss={np.mean(losses):.4f} | "
              f"unseen_rec@0.5={rec50*100:5.1f}% | syn_hard_fp={syn_fp*100:4.2f}% | "
              f"10.7h_val: {trigs:3d} trigs ({fph:.2f} FP/hr, p99.99={p9999:.3f})", flush=True)
        if score_metric > best_metric:
            best_metric = score_metric
            best_state = {k: v.clone() for k, v in model.state_dict().items()}

model.load_state_dict(best_state)
model.eval()

# Report threshold sweep on held-out sets
with torch.no_grad():
    p_sc = model(torch.from_numpy(pos_va)).reshape(-1).numpy()
    n_sc = model(torch.from_numpy(neg_syn_va)).reshape(-1).numpy()
print("\n=== HELD-OUT THRESHOLD SWEEP (patience=2) ===", flush=True)
for th in (0.35, 0.45, 0.50, 0.60, 0.70):
    trigs, fph, _, _ = eval_stream(model, val_stream, thresh=th, patience=2)
    print(f"  thresh={th:.2f} | unseen_pos_rec={np.mean(p_sc>=th)*100:5.1f}% | "
          f"unseen_hard_neg_fp={np.mean(n_sc>=th)*100:4.2f}% | 10.7h_FP={trigs:2d} ({fph:.2f}/hr)", flush=True)

# Export single self-contained ONNX file (legacy exporter keeps weights inline without external .data)
out_onnx.parent.mkdir(parents=True, exist_ok=True)
dummy = torch.zeros(1, 16, 96, dtype=torch.float32)
torch.onnx.export(
    model, dummy, str(out_onnx),
    input_names=["input"], output_names=["score"],
    opset_version=17, do_constant_folding=True, dynamo=False,
)
# Verify exported ONNX matches PyTorch identically
sess = ort.InferenceSession(str(out_onnx), providers=["CPUExecutionProvider"])
test_x = pos_va[:8]
with torch.no_grad():
    pt_out = model(torch.from_numpy(test_x)).numpy()
ort_out = np.concatenate([sess.run(None, {"input": test_x[i:i+1]})[0] for i in range(len(test_x))], axis=0)
diff = float(np.max(np.abs(pt_out - ort_out)))
print(f"\nExported {out_onnx} ({out_onnx.stat().st_size//1024} KB), max PyTorch/ONNX diff = {diff:.2e}", flush=True)
assert diff < 1e-4, f"ONNX export mismatch: {diff}"
'''


def train(name="Neutrino", out_path=None, reuse_features=False):
    """Full local training pipeline: synthesize -> embed -> train -> validate -> export .onnx."""
    out = Path(out_path) if out_path else custom_model_path(name)
    feat_dir = TRAIN_CACHE / f"feat_{slug(name)}"
    acav_p, val_p = ensure_real_negatives()
    if not (reuse_features and (feat_dir / "pos_train.npy").exists()):
        build_features(name, feat_dir)
    py = ensure_trainer_venv()
    script = TRAIN_CACHE / "train_head.py"
    script.write_text(_TRAIN_PY)
    print("\nTraining WakeNet classifier...", flush=True)
    subprocess.run([str(py), str(script), str(feat_dir), str(acav_p), str(val_p), str(out)], check=True)
    return out


def enroll(name="Neutrino", count=12):
    """Record `count` short real mic clips of the people at home saying the wake word, then retrain."""
    import sounddevice as sd
    from . import audio

    src = audio.pick_source(str(config.load().get("mic") or ""))
    if not src:
        raise SystemExit("No usable microphone found.")
    os.environ["PULSE_SOURCE"] = src
    sdir = samples_dir(name)
    sdir.mkdir(parents=True, exist_ok=True)
    existing = len(list(sdir.glob("*.wav")))
    prompts = [
        f"Say '{name}' naturally (close/normal)",
        f"Say 'Hey {name}' naturally",
        f"Say '{name}' in Spanish ('Oye {name}' / '{name}')",
        f"Say '{name}' in Portuguese ('Olá {name}' / '{name}')",
        f"Say '{name}' a bit louder or from further away",
        f"Say 'Hey {name}' quickly, as if about to give a command",
    ]
    print(f"Recording {count} clips on {src} into {sdir} ({existing} already saved).", flush=True)
    print("Each clip records for 2.2 seconds after pressing Enter.\n", flush=True)
    for i in range(count):
        hint = prompts[i % len(prompts)]
        input(f"[{i+1}/{count}] {hint} — press Enter to record...")
        print("  Recording...", end="", flush=True)
        rec = sd.rec(int(RATE * 2.2), samplerate=RATE, channels=1, dtype="float32", device="pulse")
        sd.wait()
        clip = _trim_silence(rec[:, 0], thresh=0.02, pad_s=0.1)
        peak = float(np.max(np.abs(clip))) if len(clip) else 0.0
        print(f" captured {len(clip)/RATE:.2f}s (peak={peak:.2f})", flush=True)
        fname = sdir / f"user_{int(time.time())}_{i:02d}.wav"
        pcm = np.clip(clip * 32767.0, -32768, 32767).astype("<i2")
        with wave.open(str(fname), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(RATE)
            wf.writeframes(pcm.tobytes())
    print("\nRetraining wake model with your recordings...", flush=True)
    out = train(name)
    print(f"Done! Trained model saved to {out}", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    reuse = "--reuse-features" in args
    args = [a for a in args if a != "--reuse-features"]
    cmd = args[0] if args else "train"
    nm = args[1] if len(args) > 1 else str(config.load().get("name") or "Neutrino")
    if cmd == "enroll":
        n = int(args[2]) if len(args) > 2 else 12
        enroll(nm, n)
    else:
        train(nm, reuse_features=reuse)
