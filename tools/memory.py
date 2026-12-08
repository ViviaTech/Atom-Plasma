#!/usr/bin/env python3
"""What the shell holds right now: one line, or one JSON line appended to a log (--log FILE).

RAM is PSS + swap, never VmRSS (that counts the NVIDIA mappings twice). `huge` is the part in transparent huge
pages, `vram` the video memory (NVIDIA only), `windows` the render threads (one per shell window), `helpers` the
processes plasmashell started, `screens` the enabled outputs. All MB.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def rollup(pid):
    kb = {}
    for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == "kB":
            kb[parts[0][:-1]] = int(parts[1])
    return kb


def main():
    pid = out("systemctl", "--user", "show", "-p", "MainPID", "--value", "plasma-plasmashell").strip()
    if pid in ("", "0"):
        return 1
    kb = rollup(pid)
    started = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]) / os.sysconf("SC_CLK_TCK")
    threads = []
    for t in Path(f"/proc/{pid}/task").iterdir():
        try:
            threads.append((t / "comm").read_text())
        except OSError:
            pass
    helpers = 0
    group = Path(f"/proc/{pid}/cgroup").read_text().strip().split("::", 1)[1]
    for other in Path(f"/sys/fs/cgroup{group}/cgroup.procs").read_text().split():
        if other != pid:
            try:
                k = rollup(other)
                helpers += k.get("Pss", 0) + k.get("SwapPss", 0)
            except OSError:
                pass
    vram = None
    for line in out("nvidia-smi", "pmon", "-c", "1", "-s", "m").splitlines():
        parts = line.split()
        if len(parts) > 3 and parts[1] == pid and parts[3].isdigit():
            vram = int(parts[3])
    screens = sum(1 for p in Path("/sys/class/drm").glob("card*-*/enabled") if p.read_text().strip() == "enabled")
    row = {
        "at": time.strftime("%Y-%m-%d %H:%M"),
        "up_min": round((time.clock_gettime(time.CLOCK_BOOTTIME) - started) / 60),
        "ram": round((kb.get("Pss", 0) + kb.get("SwapPss", 0)) / 1024),
        "swap": round(kb.get("SwapPss", 0) / 1024),
        "huge": round(kb.get("AnonHugePages", 0) / 1024),
        "vram": vram,
        "windows": sum(1 for t in threads if t.startswith("QSGRender")),
        "helpers": round(helpers / 1024),
        "screens": screens,
    }
    if len(sys.argv) > 2 and sys.argv[1] == "--log":
        log = Path(sys.argv[2]).expanduser()
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a") as f:
            f.write(json.dumps(row) + "\n")
    else:
        print("  ".join(f"{k} {v}" for k, v in row.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
