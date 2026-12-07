"""The voice agent's side of its light in the top strip (modules/voice/qml/AtomVoice/Horizon.qml): the speaker tells
of each clip as it starts and when it runs dry, the speech's loudness envelope, the mic's level, and the strip-component
hook that loads the light (manifest `ui.top_qml` -> modules.top_overlays -> each screen's palette `_top.overlays` ->
Glimpse's band)."""
import sys
import threading
import types
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
VOICE = ROOT / "modules/voice"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(VOICE))


class _Stream:            # sounddevice.OutputStream stand-in: takes the writes, plays nothing
    def __init__(self, **kw):
        self.written = 0

    def start(self):
        pass

    def write(self, x):
        self.written += len(x)

    def close(self):
        pass


sys.modules.setdefault("sounddevice", types.SimpleNamespace(OutputStream=_Stream))
from atomvoice import audio  # noqa: E402
from atom import modules  # noqa: E402


class Loudness(unittest.TestCase):
    def test_steps_and_range(self):
        rate = 24000
        t = np.arange(rate) / rate                       # 1 s: silent half, then a tone
        x = np.where(t < 0.5, 0.0, 0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        env = audio.loudness(x, rate, 20)
        self.assertEqual(len(env), 20)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in env))
        self.assertEqual(env[0], 0.0)
        self.assertEqual(max(env), 1.0)

    def test_silence_and_empty(self):
        self.assertEqual(audio.loudness(np.zeros(2400, np.float32), 24000), [0.0] * 2)       # (0.1 s: two steps)
        self.assertEqual(audio.loudness(np.zeros(10, np.float32), 24000), [])


class MicLevel(unittest.TestCase):
    def test_db_scale_in_tenths(self):
        self.assertEqual(audio.mic_level(np.zeros(1280, np.float32)), 0.0)
        self.assertEqual(audio.mic_level(np.zeros(0, np.float32)), 0.0)
        t = np.arange(1280) / 16000
        quiet = (0.001 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)        # about -63 dBFS: under the floor
        talk = (0.05 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)          # about -29 dBFS
        loud = (0.9 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
        self.assertEqual(audio.mic_level(quiet), 0.0)
        self.assertTrue(0.4 <= audio.mic_level(talk) <= 0.8)
        self.assertEqual(audio.mic_level(loud), 1.0)
        v = audio.mic_level(talk)
        self.assertEqual(v, round(v, 1))


class SpeakerTells(unittest.TestCase):
    def test_clip_start_then_dry(self):
        sp = audio.Speaker()
        heard, done = [], threading.Event()

        def on_clip(tag, samples, rate):
            heard.append((tag, sp.busy()))
            if tag is None:
                done.set()
        sp.on_clip = on_clip
        sp.play(np.zeros(2400, np.float32), 24000, tag="speech")
        self.assertTrue(done.wait(5))
        self.assertEqual(heard[0], ("speech", True))     # as it starts: busy ("speaking")
        self.assertEqual(heard[-1], (None, False))       # ran dry: no longer busy
        self.assertEqual(len(heard), 2)

    def test_a_failing_listener_never_stops_the_voice(self):
        sp = audio.Speaker()
        sp.on_clip = lambda *a: 1 / 0
        with self.assertLogs("atomvoice.audio", "WARNING"):
            sp.play(np.zeros(240, np.float32), 24000, tag="speech")
            self.assertTrue(sp.wait(5))


class StripComponents(unittest.TestCase):
    def test_voice_declares_its_light(self):
        ovs = {o["id"]: o for o in modules.top_overlays()}
        self.assertIn("voice", ovs)
        self.assertTrue(ovs["voice"]["qml"].endswith("modules/voice/qml/AtomVoice/Horizon.qml"))
        self.assertTrue(Path(ovs["voice"]["qml"]).is_file())
        self.assertFalse(ovs["voice"]["default"])        # (the voice module is off by default)
        self.assertTrue((VOICE / "qml/AtomVoice/horizon.frag.qsb").is_file())

    def test_core_never_names_the_module(self):
        for path in ("atom/screens.py", "plasmoids/com.viviatech.glimpse/contents/ui/main.qml",
                     "plasmoids/com.viviatech.shell/contents/ui/main.qml"):
            text = (ROOT / path).read_text()
            for needle in ('"voice"', "Horizon.qml", "AtomVoice"):
                self.assertNotIn(needle, text, f"{path} must not name {needle}")


if __name__ == "__main__":
    unittest.main()
