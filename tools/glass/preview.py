#!/usr/bin/env python3
"""Opens tools/glass/preview.qml: Atom's Liquid Glass over a screen's wallpaper, at that screen's size.

    preview.py [--screen NAME] [--light] [--shot OUT.png]

The screen is the main one unless named (its palette gives the screen-fitted wallpaper). --shot renders
offscreen at the screen's scale and saves a PNG instead of opening a window.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = Path.home() / ".local/state/rice"


def screen(name):
    """(wallpaper, logical width, logical height, scale, dark) of a screen, from its palette."""
    pals = sorted(STATE.glob("palette-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if name:
        pals = [p for p in pals if p.stem == f"palette-{name}"]
    for p in pals:
        v = json.loads(p.read_text())
        wall = v.get("_wallFit") or ""
        if not wall or not Path(wall).exists():
            continue
        from PIL import Image
        pw, ph = Image.open(wall).size
        scale = 1.0
        try:
            sys.path.insert(0, str(ROOT))
            from atom import screens
            s = next((s for s in screens.screens() if s["name"] == p.stem[len("palette-"):]), None)
            scale = float(((s or {}).get("display") or {}).get("scale", 1.0) or 1.0)
        except Exception:
            pass
        return wall, round(pw / scale), round(ph / scale), scale, v.get("_scheme", "dark") != "light"
    sys.exit("no screen palette with a fitted wallpaper (run rice.py restore)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--screen", default="")
    ap.add_argument("--light", action="store_true")
    ap.add_argument("--shot", default="")
    a = ap.parse_args()
    wall, w, h, scale, dark = screen(a.screen)
    if a.light:
        dark = False
    env = dict(os.environ)
    if a.shot:
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="rhi", QSG_RHI_BACKEND="opengl", QT_SCALE_FACTOR=str(scale))
    args = ["qml6", "-I", str(ROOT / "qml"), str(ROOT / "tools/glass/preview.qml"), "--", wall, str(w), str(h),
            "1" if dark else "0"] + ([str(Path(a.shot).resolve())] if a.shot else [])
    sys.exit(subprocess.run(args, env=env).returncode)


if __name__ == "__main__":
    main()
