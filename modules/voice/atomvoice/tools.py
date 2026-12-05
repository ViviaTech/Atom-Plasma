"""What the voice agent can do itself: read-only system checks, a few quick desktop controls, a look at the screen,
notes it keeps, timers. Every command here is fixed: the model picks from enums and never writes a command
line. Anything bigger goes to Claude Code (jobs.py)."""
import base64
import io
import logging
import subprocess
import time
from pathlib import Path

from . import config

log = logging.getLogger("atomvoice.tools")
RICE = Path.home() / ".config/plasma-rice/rice.py"


def sh(cmd, timeout=8, limit=2500):
    """Output of a fixed command line (stdout + stderr, trimmed), never raising."""
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout)
        out = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
    except subprocess.TimeoutExpired:
        out = "(timed out)"
    except OSError as e:
        out = f"(failed: {e})"
    return out[-limit:] if len(out) > limit else out


AREAS = {
    "overview": [
        ("uptime and load", "uptime"),
        ("memory", "free -h | head -2"),
        ("failed system units", "systemctl --failed --no-legend --plain | head -10"),
        ("failed user units", "systemctl --user --failed --no-legend --plain | head -10"),
        ("plasmashell", "systemctl --user is-active plasma-plasmashell.service"),
        ("gpu", "nvidia-smi --query-gpu=temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw "
                "--format=csv,noheader 2>/dev/null"),
        ("disk", "df -h / /home 2>/dev/null | tail -n +2"),
    ],
    "desktop": [
        ("plasmashell", "systemctl --user status plasma-plasmashell.service --no-pager -n 8 2>&1 | head -20"),
        ("shell warnings, last 15 min",
         "journalctl --user -u plasma-plasmashell.service --since -15min -p warning --no-pager -q | tail -25"),
        ("kwin errors, last 15 min", "journalctl --user --since -15min -p err --no-pager -q _COMM=kwin_wayland | tail -15"),
        ("atom plasma doctor", f"python3 {RICE} doctor 2>&1 | grep -v '^ok' | tail -20"),
    ],
    "audio": [
        ("default output", "pactl get-default-sink"),
        ("default input", "pactl get-default-source; pactl get-source-mute @DEFAULT_SOURCE@"),
        ("devices", "wpctl status 2>/dev/null | sed -n '/^Audio/,/^Video/p' | head -40"),
        ("pipewire units", "systemctl --user is-active pipewire.service wireplumber.service pipewire-pulse.service"),
    ],
    "gpu": [
        ("nvidia", "nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,"
                   "clocks.sm,fan.speed --format=csv 2>/dev/null"),
        ("nvidia processes", "nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader "
                             "2>/dev/null | head"),
        ("radeon igpu busy %", "cat /sys/class/drm/card*/device/gpu_busy_percent 2>/dev/null"),
        ("gpu kernel messages, last 30 min",
         "journalctl -k --since -30min --no-pager -q 2>/dev/null | grep -iE 'nvidia|amdgpu|drm|xid' | tail -10"),
    ],
    "network": [
        ("networkmanager", "nmcli -t general status"),
        ("devices", "nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device | head"),
        ("wifi signal", "nmcli -t -f ACTIVE,SSID,SIGNAL,RATE device wifi 2>/dev/null | grep '^yes'"),
        ("internet", "ping -c2 -W2 1.1.1.1 2>&1 | tail -2"),
        ("dns", "getent hosts anthropic.com >/dev/null && echo dns ok || echo dns failing"),
    ],
    "disk": [
        ("filesystems", "df -h -x tmpfs -x devtmpfs -x efivarfs 2>/dev/null"),
        ("biggest in home cache", "du -sh ~/.cache/* 2>/dev/null | sort -rh | head -6"),
    ],
    "errors": [
        ("system errors, last 30 min", "journalctl -p err --since -30min --no-pager -q 2>/dev/null | tail -25"),
        ("user errors, last 30 min", "journalctl --user -p err --since -30min --no-pager -q | tail -25"),
        ("crashes today", "coredumpctl list --since today --no-pager 2>/dev/null | tail -8"),
    ],
    "processes": [
        ("top cpu", "ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -10"),
        ("top memory", "ps -eo pid,comm,%mem,rss --sort=-%mem | head -8"),
    ],
    "updates": [
        ("pending packages", "checkupdates 2>/dev/null | wc -l"),
        ("atom update notice", "head -c 1500 ~/.local/state/rice/update-check/report.md 2>/dev/null"),
    ],
}


def check_system(area):
    parts = AREAS.get(area)
    if not parts:
        return f"unknown area {area!r}; one of: {', '.join(AREAS)}"
    return "\n\n".join(f"## {title}\n{sh(cmd) or '(nothing)'}" for title, cmd in parts)


# ---------------------------------------------------------------- quick desktop controls
def _mpris(method):
    out = sh("qdbus6 2>/dev/null | grep org.mpris.MediaPlayer2.", limit=4000).split()
    if not out:
        return "no media player is open"
    best = out[0]
    for svc in out:                           # the one playing now, if any
        st = sh(["qdbus6", svc, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player.PlaybackStatus"])
        if st.strip() == "Playing":
            best = svc
            break
    sh(["qdbus6", best, "/org/mpris/MediaPlayer2", f"org.mpris.MediaPlayer2.Player.{method}"])
    return f"{method} sent to {best.rsplit('.', 1)[-1]}"


def _restart_shell():
    sh("systemctl --user reset-failed plasma-plasmashell.service")
    out = sh("systemctl --user restart plasma-plasmashell.service", timeout=30)
    time.sleep(3)
    state = sh("systemctl --user is-active plasma-plasmashell.service")
    return f"restart issued{': ' + out if out else ''}; plasmashell is now {state}"


ACTIONS = {
    "restart_shell": ("restart the desktop shell (plasmashell)", _restart_shell, True),
    "media_play_pause": ("play or pause media", lambda: _mpris("PlayPause"), False),
    "media_next": ("next track", lambda: _mpris("Next"), False),
    "media_previous": ("previous track", lambda: _mpris("Previous"), False),
    "volume_up": ("volume up", lambda: sh("wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 8%+ && wpctl get-volume "
                                          "@DEFAULT_AUDIO_SINK@"), False),
    "volume_down": ("volume down", lambda: sh("wpctl set-volume @DEFAULT_AUDIO_SINK@ 8%- && wpctl get-volume "
                                              "@DEFAULT_AUDIO_SINK@"), False),
    "mute_toggle": ("mute or unmute the speakers", lambda: sh("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle && "
                                                              "wpctl get-volume @DEFAULT_AUDIO_SINK@"), False),
    "lock_screen": ("lock the screen", lambda: sh("loginctl lock-session") or "locked", False),
}


def look_at_screen():
    """A JPEG of the monitor in use (Spectacle, no window, no notification), at most 1568 px wide."""
    from PIL import Image
    config.RUNTIME.mkdir(parents=True, exist_ok=True)
    shot = config.RUNTIME / "screen.png"
    shot.unlink(missing_ok=True)
    sh(["spectacle", "-b", "-n", "-m", "-o", str(shot)], timeout=15)
    for _ in range(30):
        if shot.exists() and shot.stat().st_size > 0:
            break
        time.sleep(0.1)
    if not shot.exists():
        raise RuntimeError("the screenshot failed")
    img = Image.open(shot).convert("RGB")
    img.thumbnail((1568, 1568))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    shot.unlink(missing_ok=True)
    return base64.standard_b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- the tool definitions the model sees
def _tool(name, desc, props, required):
    return {"name": name, "description": desc, "strict": True, "eager_input_streaming": True,
            "input_schema": {"type": "object", "properties": props, "required": required,
                             "additionalProperties": False}}


def definitions(web_search):
    tools = [
        _tool("check_system",
              "Read-only look at the machine. Areas: overview (load, memory, failed units, shell, GPU, disk), desktop "
              "(plasmashell and KWin health, Atom Plasma's doctor), audio, gpu, network, disk, errors (recent journal "
              "errors and crashes), processes (what's using CPU and memory), updates. Fast; use it before answering "
              "any question about the computer's state.",
              {"area": {"type": "string", "enum": list(AREAS)}}, ["area"]),
        _tool("desktop_action",
              "Quick desktop controls: " + "; ".join(f"{k} = {v[0]}" for k, v in ACTIONS.items())
              + ". The system asks the user to confirm restart_shell itself.",
              {"action": {"type": "string", "enum": list(ACTIONS)}}, ["action"]),
        _tool("look_at_screen",
              "Take a screenshot of the monitor the user is on and look at it. Use when they mention something on "
              "screen (an error, a window, a game).",
              {"question": {"type": "string", "description": "what to look for"}}, ["question"]),
        _tool("delegate",
              "Hand a job to Claude Code, the full coding agent on this machine: it can read anything, run commands, "
              "edit files, search the web, and knows the user's projects and rules. Use it for anything that needs "
              "real investigation or a change. It runs in the background (minutes); you'll be told when it finishes. "
              "mode investigate = read-only, it reports findings and a proposed fix; mode fix = it may change things "
              "(the system asks the user to confirm first). Write the task as a clear, self-contained brief with "
              "everything you know (symptoms, what the user said, what check_system showed).",
              {"title": {"type": "string", "description": "3-6 words, spoken back to the user"},
               "task": {"type": "string"},
               "mode": {"type": "string", "enum": ["investigate", "fix"]}},
              ["title", "task", "mode"]),
        _tool("jobs",
              "The Claude Code jobs: list them (running and recent, with results), or cancel one by id.",
              {"action": {"type": "string", "enum": ["list", "cancel"]},
               "job_id": {"type": "string", "description": "for cancel; empty for list"}},
              ["action", "job_id"]),
        _tool("remember",
              "Save a lasting note about the user or this machine (a preference, a name, a fact they asked you to "
              "keep). Notes are part of your instructions in future conversations.",
              {"fact": {"type": "string"}}, ["fact"]),
        _tool("set_timer",
              "Speak a reminder after a delay (for example 'take the pizza out' in 20 minutes).",
              {"minutes": {"type": "number"}, "label": {"type": "string"}}, ["minutes", "label"]),
        _tool("end_conversation",
              "Stop listening for a reply after this answer: the user said goodbye, thanks, that's all, never mind, "
              "or your answer needs no reply.",
              {}, []),
    ]
    if web_search:
        tools.append({"type": "web_search_20260318", "name": "web_search", "max_uses": 3})
    return tools
