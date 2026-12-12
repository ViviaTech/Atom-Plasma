"""The shader materials: panel.py's Colorizer looks, the compiled shaders, and Atom's Liquid Glass
(qml/Atom/LiquidGlass.qml + liquid_glass.frag) drawn offscreen and held against its golden image
(tests/golden/liquid_glass.png; RICE_UPDATE=1 accepts a change, after looking at it)."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from atom import panel, util

PAL = {
    "background": "#12131a",
    "surface_lowest": "#0b0c12",
    "on_surface": "#e6e8f4",
    "primary": "#7aa2f7",
    "secondary": "#bb9af7",
    "tertiary": "#7dcfff",
    "red": "#f7768e",
    "_scheme": "dark",
}
ATOM = util.ROOT / "qml/Atom"
GOLDEN = Path(__file__).parent / "golden" / "liquid_glass.png"
UPDATE = os.environ.get("RICE_UPDATE") == "1"


class MaterialStylesTests(unittest.TestCase):
    def test_all_seven_bar_styles_registered(self):
        expected = ("solid", "satin", "aurora", "matte", "clear", "liquid", "none")
        for st in expected:
            self.assertIn(st, panel.BAR_STYLES)
            self.assertEqual(panel.bar_style({"bar": {"style": st}}), st)
        self.assertEqual(panel.bar_style({"bar": {"style": "unknown"}}), "solid")
        self.assertNotIn("fluted", panel.BAR_STYLES)

    def test_shader_bar_styles_free_and_docked(self):
        for st in ("liquid", "aurora"):
            keep, blur = panel.BAR_STYLES[st]
            self.assertLess(keep, 0.15)
            self.assertTrue(blur)
            free = panel.island_style(PAL, PAL["primary"], states=True, docked=False, style=st)
            normal = free["normal"]
            self.assertTrue(normal["blurBehind"])
            self.assertLess(normal["backgroundColor"]["alpha"], 0.08)
            self.assertEqual(normal["border"]["color"]["alpha"], 0.0)
            self.assertEqual(normal["borderSecondary"]["color"]["alpha"], 0.0)
            self.assertGreater(free["hovered"]["borderSecondary"]["color"]["alpha"], 0.4)
            self.assertGreater(free["expanded"]["borderSecondary"]["color"]["alpha"], 0.7)
            self.assertGreater(free["needsAttention"]["borderSecondary"]["color"]["alpha"], 0.6)

            docked = panel.island_style(PAL, PAL["primary"], states=True, docked=True, style=st)
            docked_solid = panel.island_style(PAL, PAL["primary"], states=True, docked=True, style="solid")
            self.assertEqual(docked, docked_solid)

            free_launcher = panel.launcher_style(PAL, docked=False, style=st)
            self.assertTrue(free_launcher["normal"]["blurBehind"])
            self.assertEqual(free_launcher["normal"]["border"]["color"]["alpha"], 0.0)
            self.assertGreater(free_launcher["hovered"]["border"]["color"]["alpha"], 0.5)
            self.assertEqual(
                panel.launcher_style(PAL, docked=True, style=st),
                panel.launcher_style(PAL, docked=True, style="solid"),
            )

    def test_satin_bar_style_uses_opaque_grain_tile(self):
        keep, blur = panel.BAR_STYLES["satin"]
        self.assertGreaterEqual(keep, 0.9)
        self.assertFalse(blur)
        free = panel.island_style(PAL, PAL["primary"], states=True, docked=False, style="satin")
        bg = free["normal"]["backgroundColor"]
        self.assertEqual(bg["sourceType"], 6)
        self.assertTrue(bg["image"]["source"].startswith("file://"))
        self.assertFalse(free["normal"]["blurBehind"])

    def test_compiled_qsb_shaders_present_and_fresh(self):
        for name in ("liquid_backdrop.frag", "aurora_backdrop.frag", "liquid_glass.frag", "aurora_glass.frag"):
            frag = ATOM / name
            qsb = ATOM / (name + ".qsb")
            self.assertTrue(frag.exists(), f"missing {frag}")
            self.assertTrue(qsb.exists(), f"missing {qsb}")
            self.assertGreater(qsb.stat().st_size, 1000)
            self.assertGreaterEqual(qsb.stat().st_mtime, frag.stat().st_mtime - 1.0,
                                    f"{qsb.name} is older than {frag.name}")


class LiquidGlassTests(unittest.TestCase):
    def test_component_feeds_every_shader_input(self):
        """A uniform the component has no property for reads 0 in the shader, silently: every input of
        liquid_glass.frag's block, and both pictures, must be a property of LiquidGlass.qml."""
        frag = (ATOM / "liquid_glass.frag").read_text()
        block = re.search(r"uniform buf \{(.*?)\};", frag, re.S).group(1)
        names = re.findall(r"^\s*(?:float|vec2|vec3|vec4|mat4)\s+(\w+);", block, re.M)
        names += re.findall(r"uniform sampler2D (\w+);", frag)
        qml = (ATOM / "LiquidGlass.qml").read_text()
        props = set(re.findall(r"^\s*(?:readonly\s+)?property\s+\w+\s+(\w+)", qml, re.M))
        missing = [n for n in names if not n.startswith("qt_") and n not in props]
        self.assertGreater(len(names), 40)
        self.assertEqual(missing, [])

    @unittest.skipUnless(shutil.which("qml6"), "needs qml6 (qt6-declarative)")
    def test_drawn_as_golden(self):
        from PIL import Image, ImageDraw
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            # a picture with colour, soft gradients and hard lines, so every bend and blur shows
            back = Image.new("RGB", (480, 260))
            px = back.load()
            for y in range(260):
                for x in range(480):
                    px[x, y] = (int(40 + 160 * x / 479), int(30 + 120 * y / 259), int(170 - 120 * x / 479))
            d = ImageDraw.Draw(back)
            for x in range(0, 480, 24):
                d.line([(x, 0), (x, 259)], fill=(240, 235, 210), width=2)
            for y in range(6, 260, 30):
                d.line([(0, y), (479, y)], fill=(20, 20, 30), width=3)
            d.ellipse([300, 40, 380, 120], fill=(255, 120, 60))
            src, out = os.path.join(tmp, "back.png"), os.path.join(tmp, "out.png")
            back.save(src)
            # the scene and LiquidGlass side by side, without `import Atom` (see tests/qml/liquid_glass.qml)
            scene = Path(tmp) / "scene"
            scene.mkdir()
            for f in (Path(__file__).parent / "qml" / "liquid_glass.qml", ATOM / "LiquidGlass.qml", ATOM / "liquid_glass.frag.qsb"):
                shutil.copy(f, scene / f.name)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="rhi", QSG_RHI_BACKEND="opengl",
                       QT_FORCE_STDERR_LOGGING="1", QT_SCALE_FACTOR="1")
            run = subprocess.run(["qml6", str(scene / "liquid_glass.qml"), "--", src, out],
                                 env=env, capture_output=True, text=True, timeout=60)
            self.assertTrue(os.path.exists(out), run.stderr)
            noise = [line for line in run.stderr.splitlines()
                     if any(w in line for w in ("Error", "Binding loop", "is not defined", "Cannot", "Unable to assign", "timed out", "Mipmap"))]
            self.assertEqual(noise, [], run.stderr)
            got = np.asarray(Image.open(out).convert("RGB")).astype(int)
            base = np.asarray(back).astype(int)
            # beside the glass (and its shadow) the picture is untouched
            self.assertLessEqual(np.abs(got[0:8, 0:480] - base[0:8, 0:480]).max(), 2)
            self.assertLessEqual(np.abs(got[130:190, 0:240] - base[130:190, 0:240]).max(), 2)
            # in the middle of the dark lens: the picture behind, darkened by the tint
            mid = got[58:68, 100:140].mean(axis=(0, 1))
            self.assertTrue((mid < base[58:68, 100:140].mean(axis=(0, 1)) * 0.6).all(), mid)
            if UPDATE or not GOLDEN.exists():
                GOLDEN.parent.mkdir(exist_ok=True)
                shutil.copy(out, GOLDEN)
                return
            want = np.asarray(Image.open(GOLDEN).convert("RGB")).astype(int)
            diff = np.abs(got - want).max(axis=2)
            # (GPUs and drivers differ a little in filtering and mipmaps)
            self.assertLess(diff.mean(), 1.0, f"Liquid Glass drew differently from {GOLDEN} (RICE_UPDATE=1 accepts it)")
            self.assertLess(np.percentile(diff, 99.5), 24, f"Liquid Glass drew differently from {GOLDEN} (RICE_UPDATE=1 accepts it)")


if __name__ == "__main__":
    unittest.main()
