"""Sound in and out, through PipeWire's PulseAudio side (so the streams have a name and the mic can be picked).

    Mic       16 kHz mono frames of 80 ms on a queue; never a Bluetooth headset's mic (opening it would switch
              the headset to its call profile and wreck the movie's sound)
    Speaker   plays float32 clips one after another on its own thread; stop() cuts it off at once
    Ducker    turns the other apps' streams down while the agent talks, and back to where they were after
    chime()   the soft tones for listening, done, error
"""
import json
import logging
import os
import queue
import subprocess
import threading
import time

import numpy as np
import sounddevice as sd

log = logging.getLogger("atomvoice.audio")

RATE = 16000
FRAME = 1280                    # 80 ms: what the wake word model steps on
APP_NAME = "Atom Voice"
AEC_SOURCE = "atom_voice_mic"   # PipeWire WebRTC echo-cancel + AGC + NS virtual source
os.environ.setdefault("PULSE_PROP", f"application.name='{APP_NAME}' application.icon_name=audio-input-microphone")


def _pactl_json(*args):
    r = subprocess.run(["pactl", "-f", "json", *args], capture_output=True, text=True, timeout=5)
    return json.loads(r.stdout or "[]") if r.returncode == 0 else []


def pick_source(want=""):
    """The PipeWire source to listen on: the first whose name or description holds `want`, else our WebRTC
    echo-cancelled virtual mic (`atom_voice_mic`) when installed and the physical default isn't a Bluetooth
    headset, else the physical default. None when that is a Bluetooth headset (see the module doc)."""
    sources = _pactl_json("list", "sources")
    if want:
        for s in sources:
            name, desc = s.get("name", ""), s.get("description", "")
            if ".monitor" not in name and (want.lower() in name.lower() or want.lower() in desc.lower()):
                return None if name.startswith("bluez_") else name
        log.warning("no source matches %r; using the default", want)
    r = subprocess.run(["pactl", "get-default-source"], capture_output=True, text=True, timeout=5)
    default = r.stdout.strip()
    if not default or default.startswith("bluez_"):
        return None
    if any(s.get("name") == AEC_SOURCE for s in sources):
        return AEC_SOURCE
    return default


def source_muted(name):
    r = subprocess.run(["pactl", "get-source-mute", name], capture_output=True, text=True, timeout=5)
    if r.stdout.strip().endswith("yes"):
        return True
    if name == AEC_SOURCE:                          # (also honor hardware mute on the physical mic behind AEC)
        r2 = subprocess.run(["pactl", "get-source-mute", "@DEFAULT_SOURCE@"], capture_output=True, text=True, timeout=5)
        return r2.stdout.strip().endswith("yes")
    return False


def frame_db(frame):
    """RMS loudness of one float32 audio frame in dBFS (-90..0)."""
    x = np.asarray(frame, np.float32)
    rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
    return round(20.0 * float(np.log10(max(rms, 1e-9))), 1)


class Mic:
    def __init__(self):
        self.q = queue.Queue(maxsize=400)          # 32 s of slack
        self.stream = None
        self.source = None

    def start(self, source):
        self.source = source
        os.environ["PULSE_SOURCE"] = source
        self.stream = sd.InputStream(device="pulse", samplerate=RATE, channels=1, dtype="float32",
                                     blocksize=FRAME, callback=self._cb)
        self.stream.start()
        log.info("listening on %s", source)

    def _cb(self, indata, frames, t, status):
        try:
            self.q.put_nowait(indata[:, 0].copy())
        except queue.Full:                          # (the reader stalled: drop the oldest)
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass

    def read(self, timeout=0.5):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def drain(self):
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break

    def stop(self):
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    @property
    def alive(self):
        return bool(self.stream and self.stream.active)


def loudness(samples, rate, hz=20):
    """A clip's loudness `hz` times a second, 0..1 (RMS per step over the clip's loudest step, eased so quiet
    syllables still show): the top strip's light follows the voice with it (Horizon.qml)."""
    x = np.asarray(samples, np.float32)
    step = max(1, int(rate) // hz)
    n = len(x) // step
    if n == 0:
        return []
    rms = np.sqrt(np.mean(x[:n * step].reshape(n, step) ** 2, axis=1))
    peak = float(rms.max())
    if peak <= 1e-6:
        return [0.0] * n
    return [round(float(v), 2) for v in (rms / peak) ** 0.6]


def mic_level(frame, floor_db=-50.0, top_db=-16.0):
    """How loud a mic frame is, 0..1 in tenths on a dB scale (`floor_db` and quieter -> 0, `top_db` -> 1): the
    top strip's light ripples with the user's voice by it while it listens (Horizon.qml)."""
    x = np.asarray(frame, np.float32)
    rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
    if rms <= 1e-9:
        return 0.0
    db = 20.0 * float(np.log10(rms))
    return round(min(1.0, max(0.0, (db - floor_db) / (top_db - floor_db))), 1)


class Speaker:
    """Clips play in order on one thread. `stop()` empties the queue and cuts the clip playing now.
    `on_clip(tag, samples, rate)` hears of each clip as it starts, and `on_clip(None, None, 0)` once the queue
    runs dry (the state file says "speaking" at once instead of at the next housekeeping)."""

    def __init__(self):
        self.on_clip = None
        self.q = queue.Queue()
        self._cut = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self.playing_since = 0.0
        self.last_end = 0.0
        threading.Thread(target=self._run, name="speaker", daemon=True).start()

    def play(self, samples, rate, tag=None):
        self._idle.clear()
        self.q.put((np.asarray(samples, np.float32), int(rate), tag))

    def stop(self):
        self._cut.set()
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break

    def busy(self):
        return not self._idle.is_set()

    def _tell(self, tag, samples, rate):
        if self.on_clip:
            try:
                self.on_clip(tag, samples, rate)
            except Exception as e:                  # (only the bar's light: never worth stopping the voice)
                log.warning("on_clip failed: %s", e)

    def wait(self, timeout=None):
        return self._idle.wait(timeout)

    def _run(self):
        stream, stream_rate, idle_since = None, 0, time.monotonic()
        while True:
            try:
                samples, rate, tag = self.q.get(timeout=0.25)
            except queue.Empty:
                if self.q.empty():
                    if not self._idle.is_set():
                        self.last_end = time.monotonic()
                        self._idle.set()
                        self._tell(None, None, 0)
                if stream and time.monotonic() - idle_since > 3:
                    stream.close()                  # (an open stream keeps a Bluetooth headset awake)
                    stream = None
                continue
            self._idle.clear()
            self._cut.clear()
            try:
                if stream is None or stream_rate != rate:
                    if stream:
                        stream.close()
                    stream = sd.OutputStream(device="pulse", samplerate=rate, channels=1, dtype="float32",
                                             blocksize=0, latency="low")
                    stream.start()
                    stream_rate = rate
                    stream.write(np.zeros(int(rate * 0.04), np.float32))   # (wakes a sleeping sink cleanly)
                self.playing_since = time.monotonic()
                self._tell(tag, samples, rate)
                step = rate // 20                    # 50 ms writes: stop() lands within one
                for i in range(0, len(samples), step):
                    if self._cut.is_set():
                        break
                    stream.write(samples[i:i + step])
            except Exception as e:
                log.warning("playback failed: %s", e)
                if stream:
                    stream.close()
                stream = None
            idle_since = time.monotonic()
            if self.q.empty():
                self.last_end = time.monotonic()
                self._idle.set()
                self._tell(None, None, 0)


class Ducker:
    """Other apps' streams down to `level` of their volume while ducked; restore() puts back exactly what was
    there (streams that went away meanwhile are skipped)."""

    def __init__(self):
        self.saved = {}
        self.lock = threading.Lock()

    def duck(self, level=0.3):
        with self.lock:
            if self.saved:
                return
            me = str(os.getpid())
            for s in _pactl_json("list", "sink-inputs"):
                props = s.get("properties", {})
                if props.get("application.process.id") == me or props.get("application.name") == APP_NAME:
                    continue
                vols = [ch["value"] for ch in (s.get("volume") or {}).values() if "value" in ch]
                if not vols or max(vols) == 0:
                    continue
                self.saved[s["index"]] = vols
                subprocess.run(["pactl", "set-sink-input-volume", str(s["index"]),
                                *[str(int(v * level)) for v in vols]], capture_output=True, timeout=5)

    def restore(self):
        with self.lock:
            for idx, vols in self.saved.items():
                subprocess.run(["pactl", "set-sink-input-volume", str(idx), *[str(v) for v in vols]],
                               capture_output=True, timeout=5)
            self.saved = {}


# ---------------------------------------------------------------- chimes: soft, short, never sharp
_CHIME_RATE = 48000


def _tone(notes, dur=0.11, gap=0.025, vol=0.10):
    out = []
    for f in notes:
        n = int(_CHIME_RATE * dur)
        t = np.arange(n) / _CHIME_RATE
        env = np.minimum(1.0, t / 0.012) * np.exp(-t * 9.0)          # quick soft attack, gentle decay
        w = np.sin(2 * np.pi * f * t) + 0.18 * np.sin(4 * np.pi * f * t)
        out += [vol * env * w, np.zeros(int(_CHIME_RATE * gap))]
    tail = np.zeros(int(_CHIME_RATE * 0.06))
    return np.concatenate(out + [tail]).astype(np.float32)


CHIMES = {
    "listen": _tone([659.3, 987.8]),            # E5 -> B5, rising: "I'm listening"
    "done": _tone([987.8, 659.3], vol=0.07),     # falling: "back to waiting"
    "error": _tone([220.0, 196.0], dur=0.16, vol=0.09),
    "job": _tone([784.0, 987.8, 1174.7], dur=0.09, vol=0.08),   # G5 B5 D6: a job finished
}


def chime(speaker, name):
    speaker.play(CHIMES[name], _CHIME_RATE, tag="chime")
