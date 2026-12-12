"""Session sampler: every few seconds while a game runs, record CPU load, GPU
clocks/temperature/power/VRAM/throttle reasons (NVML) and how much the shader
cache grew (= the driver compiling). At the end, summarise into the session
JSON, folding in the MangoHud fps log when there is one."""

import csv
import ctypes
import json
import os
import statistics
import time
from pathlib import Path

from . import paths

THERMAL = 0x20 | 0x40      # SW / HW thermal slowdown
POWER_CAP = 0x4 | 0x80     # SW power cap / HW power brake
COMPILE_BYTES = 256 * 1024  # cache growth per interval that counts as compiling


class Nvml:
    def __init__(self):
        self.lib = ctypes.CDLL("libnvidia-ml.so.1")
        if self.lib.nvmlInit_v2() != 0:
            raise OSError("nvmlInit failed")
        self.h = ctypes.c_void_p()
        if self.lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.h)) != 0:
            raise OSError("no NVIDIA device")
        self._reasons = getattr(self.lib, "nvmlDeviceGetCurrentClocksEventReasons", None) or \
            self.lib.nvmlDeviceGetCurrentClocksThrottleReasons

    def _uint(self, fn, *args):
        v = ctypes.c_uint()
        return v.value if fn(self.h, *args, ctypes.byref(v)) == 0 else None

    def read(self):
        class Util(ctypes.Structure):
            _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

        class Mem(ctypes.Structure):
            _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong),
                        ("used", ctypes.c_ulonglong)]
        u, m, r = Util(), Mem(), ctypes.c_ulonglong()
        util = u.gpu if self.lib.nvmlDeviceGetUtilizationRates(self.h, ctypes.byref(u)) == 0 else None
        mem = m if self.lib.nvmlDeviceGetMemoryInfo(self.h, ctypes.byref(m)) == 0 else None
        reasons = r.value if self._reasons(self.h, ctypes.byref(r)) == 0 else None
        power = self._uint(self.lib.nvmlDeviceGetPowerUsage)
        return {
            "gpu_util": util,
            "gpu_clock": self._uint(self.lib.nvmlDeviceGetClockInfo, 0),
            "mem_clock": self._uint(self.lib.nvmlDeviceGetClockInfo, 2),
            "gpu_temp": self._uint(self.lib.nvmlDeviceGetTemperature, 0),
            "power_w": round(power / 1000, 1) if power is not None else None,
            "vram_mib": mem.used // 2**20 if mem else None,
            "vram_total_mib": mem.total // 2**20 if mem else None,
            "reasons": reasons,
        }


def _cpu_times():
    out = {}
    with open("/proc/stat") as f:
        for line in f:
            if not line.startswith("cpu"):
                break
            parts = line.split()
            vals = list(map(int, parts[1:]))
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            out[parts[0]] = (sum(vals), idle)
    return out


def _cpu_busy(a, b):
    res = {}
    for k in b:
        if k in a:
            dt, di = b[k][0] - a[k][0], b[k][1] - a[k][1]
            res[k] = 100.0 * (dt - di) / dt if dt > 0 else 0.0
    total = res.pop("cpu", 0.0)
    return round(total, 1), round(max(res.values(), default=0.0), 1)


def _cache_bytes(d):
    total = 0
    if d and os.path.isdir(d):
        for dp, _, files in os.walk(d):
            for n in files:
                try:
                    total += os.stat(os.path.join(dp, n)).st_size
                except OSError:
                    pass
    return total


def _alive(pid, start):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[19] == start
    except (OSError, IndexError):
        return False


FIELDS = ["t", "elapsed_s", "cpu_pct", "cpu_max_core", "gpu_util", "gpu_clock", "mem_clock",
          "gpu_temp", "power_w", "vram_mib", "reasons", "cache_mb", "cache_delta_kb"]


def sample(pid, start, meta_path, interval=5.0, max_hours=36):
    meta_path = Path(meta_path)
    meta = json.loads(meta_path.read_text())
    csv_path = meta_path.with_suffix(".csv")
    try:
        nv = Nvml()
    except OSError:
        nv = None
    cache_dir = meta.get("cache_watch")
    t0 = time.time()
    prev_cpu, prev_cache = _cpu_times(), _cache_bytes(cache_dir)
    meta["cache_start_mb"] = round(prev_cache / 2**20, 1)
    vram_total = None
    with csv_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        nxt = t0 + interval
        while _alive(pid, start) and time.time() - t0 < max_hours * 3600:
            time.sleep(min(1.0, max(0.0, nxt - time.time())))
            if time.time() < nxt:
                continue
            nxt += interval
            cpu = _cpu_times()
            total, top = _cpu_busy(prev_cpu, cpu)
            prev_cpu = cpu
            cache = _cache_bytes(cache_dir)
            row = {"t": round(time.time(), 1), "elapsed_s": round(time.time() - t0),
                   "cpu_pct": total, "cpu_max_core": top,
                   "cache_mb": round(cache / 2**20, 1),
                   "cache_delta_kb": max(0, cache - prev_cache) // 1024}
            prev_cache = cache
            if nv:
                try:
                    g = nv.read()
                    vram_total = g.pop("vram_total_mib") or vram_total
                    row.update(g)
                except OSError:
                    pass
            w.writerow(row)
            f.flush()
    meta["end"] = time.time()
    meta["vram_total_mib"] = vram_total
    meta["summary"] = summarize(csv_path, meta)
    paths.write_json(meta_path, meta)
    paths.log(f"session {meta.get('appid')} ended: {meta['summary'].get('headline')}")


def _num(rows, k):
    return [float(r[k]) for r in rows if r.get(k) not in (None, "")]


def _mean(vals, nd=0):
    return round(statistics.mean(vals), nd or None) if vals else None


def _pct(rows, mask):
    vals = [int(r["reasons"]) for r in rows if r.get("reasons") not in (None, "")]
    return round(100 * sum(1 for v in vals if v & mask) / len(vals)) if vals else None


def fps_from_mangohud(meta):
    """Average and 1% low fps from the biggest MangoHud log of this session."""
    d = meta.get("fps_dir")
    if not d or not os.path.isdir(d):
        return None
    start, end = meta.get("start", 0), meta.get("end") or time.time()
    logs = [p for p in Path(d).glob("*.csv") if not p.name.endswith("_summary.csv")
            and start - 5 <= p.stat().st_mtime <= end + 600]
    if not logs:
        return None
    log = max(logs, key=lambda p: p.stat().st_size)
    fps, elapsed = [], []
    with log.open(errors="replace") as fh:
        header = None
        for line in fh:
            cols = line.strip().split(",")
            if header is None:
                if cols and cols[0] == "fps":
                    header = cols
                continue
            try:
                row = dict(zip(header, cols))
                fps.append(float(row["fps"]))
                elapsed.append(float(row.get("elapsed", 0)) / 1e9)
            except (KeyError, ValueError):
                pass
    if len(fps) < 10:
        return None
    s = sorted(fps)
    return {"file": str(log), "avg": round(statistics.mean(fps), 1),
            "low1": round(s[max(0, len(s) // 100 - 1)], 1), "samples": len(fps),
            "series": list(zip(elapsed, fps))}


def summarize(csv_path, meta):
    with open(csv_path, newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return {"headline": "no samples"}
    dur = float(rows[-1]["elapsed_s"]) / 60
    deltas = _num(rows, "cache_delta_kb")
    interval_min = (dur / len(rows)) if rows else 0
    compiling = [float(r["elapsed_s"]) for r in rows
                 if float(r.get("cache_delta_kb") or 0) * 1024 >= COMPILE_BYTES]
    s = {
        "minutes": round(dur, 1),
        "cpu_avg": _mean(_num(rows, "cpu_pct"), 1),
        "cpu_busiest_core_avg": _mean(_num(rows, "cpu_max_core"), 1),
        "shader_cache_growth_mb": round(sum(deltas) / 1024, 1),
        "compiling_minutes": round(len(compiling) * interval_min, 1),
        "last_compile_minute": round(compiling[-1] / 60, 1) if compiling else None,
    }
    if _num(rows, "gpu_clock"):
        s.update({
            "gpu_util_avg": _mean(_num(rows, "gpu_util")),
            "gpu_clock_avg": _mean(_num(rows, "gpu_clock")),
            "gpu_temp_avg": _mean(_num(rows, "gpu_temp")),
            "gpu_temp_max": int(max(_num(rows, "gpu_temp"), default=0)) or None,
            "power_avg_w": _mean(_num(rows, "power_w"), 1),
            "vram_peak_mib": int(max(_num(rows, "vram_mib"), default=0)) or None,
            "vram_total_mib": meta.get("vram_total_mib"),
            "thermal_limited_pct": _pct(rows, THERMAL),
            "power_limited_pct": _pct(rows, POWER_CAP),
        })
    fps = fps_from_mangohud(meta)
    buckets = []
    for i in range(0, int(dur // 10) + 1):
        b = [r for r in rows if i * 600 <= float(r["elapsed_s"]) < (i + 1) * 600]
        if not b:
            continue
        e = {"from_min": i * 10, "cpu": _mean(_num(b, "cpu_pct")),
             "compile_mb": round(sum(_num(b, "cache_delta_kb")) / 1024, 1)}
        if _num(b, "gpu_clock"):
            e.update(gpu_clock=_mean(_num(b, "gpu_clock")),
                     temp=_mean(_num(b, "gpu_temp")),
                     thermal_pct=_pct(b, THERMAL))
        if fps:
            # MangoHud's clock starts ~1 s after ours; close enough for 10-min buckets
            f = [v for t, v in fps["series"] if i * 600 <= t < (i + 1) * 600]
            if f:
                e["fps"] = round(statistics.mean(f))
        buckets.append(e)
    s["timeline"] = buckets
    if fps:
        fps.pop("series")
        s["fps"] = fps
    parts = [f"{s['minutes']:.0f} min"]
    if fps:
        parts.append(f"{fps['avg']:.0f} fps avg ({fps['low1']:.0f} 1% low)")
    parts.append(f"shaders +{s['shader_cache_growth_mb']:.0f} MB"
                 + (f", compiling until min {s['last_compile_minute']:.0f}" if compiling else ""))
    if s.get("thermal_limited_pct") is not None:
        parts.append(f"GPU heat-limited {s['thermal_limited_pct']}%")
    if s.get("vram_peak_mib"):
        parts.append(f"VRAM peak {s['vram_peak_mib']}/{s.get('vram_total_mib') or '?'} MiB")
    s["headline"] = " · ".join(parts)
    return s
