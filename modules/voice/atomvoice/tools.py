"""What the voice agent can do itself: read-only system checks, a few quick desktop controls, a look at the screen,
notes it keeps, timers. Every command here is fixed: the model picks from enums and never writes a command
line. Anything bigger goes to Claude Code (jobs.py)."""
import base64
import io
import json
import logging
import re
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
        ("kwin errors, last 15 min",
         "journalctl --user --since -15min -p err --no-pager -q _COMM=kwin_wayland | tail -15"),
        ("atom desktop doctor", f"python3 {RICE} doctor 2>&1 | grep -v '^ok' | tail -20"),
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


TV_FOCUS = Path.home() / ".config/plasma-rice/bin/tv-focus.py"


def _tv_focus_summary(d):
    """tv-focus's JSON as one line the model can say."""
    tv = d.get("tv") or {}
    tv_name = tv.get("label") or tv.get("name") or tv.get("connector") or "the TV"
    if d.get("on"):
        line = f"TV focus mode is ON: only {tv_name} is lit; the other screens (laptop panel included) are dark"
        if d.get("windows_saved"):
            line += f", {d['windows_saved']} windows tucked away"
        return line + ". tv_focus_off brings everything back."
    others = ", ".join(o.get("label") or o.get("connector") or "?" for o in d.get("others") or [] if o.get("enabled"))
    if not d.get("available"):
        return f"TV focus mode is off, and no TV is connected (screens on: {others or 'none'})."
    return f"TV focus mode is off; {tv_name} is connected and ready (screens on: {others or 'none'})."


def _tv_focus(cmd):
    """Run `tv-focus.py status|on|off` (fixed, no options) and summarize its answer."""
    try:
        r = subprocess.run([str(TV_FOCUS), cmd], capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return f"tv-focus {cmd} timed out"
    except OSError as e:
        return f"tv-focus {cmd} failed: {e}"
    if r.returncode != 0:
        why = (r.stderr or r.stdout).strip().splitlines()
        return f"tv-focus {cmd} failed: {why[0] if why else f'exit {r.returncode}'}"
    try:
        return _tv_focus_summary(json.loads(r.stdout))
    except (ValueError, AttributeError):
        return r.stdout.strip()[-1500:] or f"tv-focus {cmd} done"


ACTIONS = {
    "restart_shell": ("restart the desktop shell (plasmashell)", _restart_shell, True),
    "tv_focus_status": ("tell whether TV focus mode is on and whether a TV is connected",
                        lambda: _tv_focus("status"), False),
    "tv_focus_on": ("turn on TV focus mode (only the TV stays on; the laptop and desk screens go dark)",
                    lambda: _tv_focus("on"), True),
    "tv_focus_off": ("turn off TV focus mode and bring the other screens and windows back",
                     lambda: _tv_focus("off"), False),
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


def look_at_screen(screen=""):
    """A JPEG of the active monitor (or a named monitor / 'all'), at most 1568 px wide."""
    from . import desktop
    return desktop.capture_screen(screen)


# ---------------------------------------------------------------- the tool definitions the model sees
USER_ASKED = {"type": "boolean",
              "description": "true only when the user's own words plainly asked for this exact action; then nobody "
                             "asks them to confirm. false when it's your idea or the transcript is unclear."}


def question(desc):
    """An action's description as a short spoken question: "Shall I restart the desktop shell?"."""
    return f"Shall I {re.sub(r'\s*\([^)]*\)', '', desc).strip()}?"


def _tool(name, desc, props, required):
    return {"name": name, "description": desc, "strict": True, "eager_input_streaming": True,
            "input_schema": {"type": "object", "properties": props, "required": required,
                             "additionalProperties": False}}


def definitions(web_search):
    tools = [
        _tool("check_system",
              "Read-only look at the machine. Areas: overview (load, memory, failed units, shell, GPU, disk), desktop "
              "(plasmashell and KWin health, Atom Desktop's doctor), audio, gpu, network, disk, errors (recent journal "
              "errors and crashes), processes (what's using CPU and memory), updates. Fast; use it before answering "
              "any question about the computer's state.",
              {"area": {"type": "string", "enum": list(AREAS)}}, ["area"]),
        _tool("desktop_action",
              "Quick desktop controls: " + "; ".join(f"{k} = {v[0]}" for k, v in ACTIONS.items())
              + ". restart_shell and tv_focus_on need a spoken yes unless the user plainly asked (the system asks). "
              "TV focus mode darkens every screen but the TV, laptop panel included: after turning it on, add the way "
              "back in a few words (\"Ask me to turn it off.\").",
              {"action": {"type": "string", "enum": list(ACTIONS)},
               "user_asked": USER_ASKED},
              ["action", "user_asked"]),
        _tool("look_at_screen",
              "Take a screenshot of the active monitor, all monitors, or a named monitor ('tv', 'main', 'left', "
              "'laptop'). Use when they mention something on screen or to verify a visual change.",
              {"question": {"type": "string", "description": "what to look for"},
               "screen": {"type": "string", "description": "optional monitor: '', 'tv', 'main', 'left', 'laptop', 'all'"}},
              ["question"]),
        _tool("window_control",
              "Inspect or control desktop windows via KWin 6: list (screens + open windows), focus, move (to a named "
              "screen like 'tv', 'main', 'left', 'laptop', '4k', '1440p'), fullscreen, unfullscreen, maximize, "
              "minimize, close.",
              {"action": {"type": "string",
                          "enum": ["list", "focus", "move", "fullscreen", "unfullscreen", "maximize", "minimize", "close"]},
               "match": {"type": "string", "description": "substring of app class or window title (e.g. 'zen', 'youtube')"},
               "window_id": {"type": "string", "description": "exact KWin internalId from list, if known"},
               "screen": {"type": "string", "description": "target screen for move: 'tv', 'main', 'left', 'laptop', etc."}},
              ["action"]),
        _tool("open_app_or_url",
              "Open a URL in Zen browser or launch a desktop application, optionally placing and focusing it on a "
              "specific monitor ('tv', 'main', 'left', 'laptop').",
              {"target": {"type": "string", "description": "URL (https://...) or app name ('zen', 'spotify', 'terminal')"},
               "screen": {"type": "string", "description": "optional target screen ('tv', 'main', 'left', 'laptop')"},
               "new_window": {"type": "boolean", "description": "open URL in a fresh window instead of a tab"}},
              ["target"]),
        _tool("youtube_search",
              "Search YouTube and return top results with exact title, channel, duration and watch URL so you can "
              "pick the right official video before opening it.",
              {"query": {"type": "string"},
               "limit": {"type": "integer", "description": "number of results (default 6)"}},
              ["query"]),
        _tool("desktop_input",
              "Send fast keyboard keys/shortcuts ('f' for YouTube fullscreen, 'k' or 'space' to play/pause, 'ctrl+w' "
              "to close a tab, 'ctrl+l', 'return') or type text into the currently focused window.",
              {"action": {"type": "string", "enum": ["key", "type"]},
               "keys": {"type": "string", "description": "space-separated key steps for action='key', e.g. 'f' or 'ctrl+w'"},
               "text": {"type": "string", "description": "literal text for action='type'"}},
              ["action"]),
        _tool("device_control",
              "Control screen brightness (laptop + external DDC displays), keyboard RGB lights ('laptop', 'razer', "
              "'all'), QuadCast mic LED ('off', 'dim', or hex), or Atom room lights.",
              {"target": {"type": "string", "enum": ["brightness", "keyboard_lights", "mic_light", "room"]},
               "action": {"type": "string", "enum": ["status", "on", "off", "set", "dim", "auto"]},
               "value": {"type": "string", "description": "percentage 0..100, 'min'/'max', #RRGGBB color, or scene name"},
               "device": {"type": "string", "description": "optional device: 'all', 'laptop', 'razer', display number, or room label"}},
              ["target", "action"]),
        _tool("delegate",
              "Start a subagent: Claude Code, the full agent on this machine. It can read anything, run commands, "
              "edit files, search the web, and knows the user's projects, notes and rules. It runs in the background; "
              "its result comes back to you when it finishes. "
              "size quick = a lookup, or finding and running one command or script; always Haiku at medium effort, "
              "done in seconds to a few minutes. size job = real work (debugging, building, editing code or configs, "
              "research); runs the model and effort given. act false = look only, changes nothing; act true = it may "
              "run commands and change things. Write the task as a self-contained brief with everything you know: "
              "the user's words, names, numbers, any hint about where it is.",
              {"title": {"type": "string",
                         "description": "2-5 words, an action phrase: 'run command 477', 'fix the audio crackle'"},
               "task": {"type": "string"},
               "size": {"type": "string", "enum": ["quick", "job"]},
               "act": {"type": "boolean"},
               "model": {"type": "string", "enum": ["haiku", "sonnet", "opus", "fable"],
                         "description": "for a job: the one the user named (quick always uses haiku)"},
               "effort": {"type": "string", "enum": ["auto", "low", "medium", "high", "xhigh", "max"],
                          "description": "for a job: the one the user named, else auto"},
               "user_asked": USER_ASKED},
              ["title", "task", "size", "act", "model", "effort", "user_asked"]),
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
