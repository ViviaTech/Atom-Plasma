#!/usr/bin/env python3
"""Update check: every evening at 20:00 a headless Claude Code reviews the updates CachyOS has waiting
and grades them, and the desk Clawd holds up a bubble under the clock with the reason. Nothing is ever
installed. Three levels:

    recommended  worth installing this week: a low-severity security fix, a notable bug fix for this
                 hardware, a measured performance gain, or a backlog: 10+ days since the last full
                 update, 200+ updates waiting, or a partial upgrade (packages installed against newer
                 repos without the rest). Bubble only, no popup.
    important    a medium-severity security fix, a serious bug fix that hits this PC, a held package's
                 next version, or 30+ days since the last full update. A notification.
    URGENT       a high or critical security fix (CVSS 7.0+, by NVD's score when it has one) in software
                 this PC runs, or any hole exploited in the wild (CISA's list, via NVD). A notification
                 that stays.

    update-check.py              when the next check runs, what the last one found, the open notice
    update-check.py --force      review every waiting update now (raises the notice if it finds
                                 something new); the 20:00 check still runs
    update-check.py --dry-run    review every waiting update now and print the report: no notice, no state
    update-check.py --status     print the open notice as JSON ("none" if there is none)
    update-check.py --ack        mark it seen (a click on Clawd's bubble)
    update-check.py --clear      drop it
    update-check.py --remind     for Claude Code's UserPromptSubmit hook: while a notice is open, tell
                                 Claude about it and where the report is
    update-check.py --scheduled  the 20:00 timer: reviews the updates that are new since the last check
    update-check.py --tidy       the hourly timer: puts away the parts of a notice whose updates are
                                 installed, and retries a 20:00 check that failed or waited for Claude
                                 usage, until midnight

How it decides: the code gathers the waiting updates (checkupdates, paru -Qua), the Arch security
tracker advisories they fix, the latest Arch and CachyOS news, the held packages and, from pacman.log,
the last full update. It picks the MUST CHECK items: watched packages (WATCH: the base system, drivers,
and software that faces the network or opens untrusted files) with a new upstream version, and held
packages past their skipped version. Claude (web tools only) looks each one up (changelog AND security
advisories), names its source, lists every CVE the updates fix and proposes a level; a run that made
no lookups is asked once more. Then the code grades (grade()): each CVE is checked against NVD (its
score, and whether CISA lists it as exploited), the tracker's severities and the holds set floors, and
URGENT needs a security fix behind it. The backlog is measured by the code alone (backlog_reason()).

The notice keeps one reason per finding (a verdict, the backlog) and shows the highest level; a reason
goes away once its packages are installed, or after a full update for the backlog. A reason never
repeats for the same upstream versions at the same level; a higher level raises it again.

The notice is ~/.local/state/rice/cachy-update.json (the desk widget watches it with ClaudeAsk.qml, like
ask.sh's check-ins); ~/.local/state/rice/update-check/ holds report.md, state.json, prompt.txt (what
Claude was given) and last-output.jsonl (its whole run).
settings.json "update_check": {"model": "sonnet", "holds": {name: {"skip", "why"}}, "backlog_days": 10,
"stale_days": 30, "backlog_count": 200}.
A hold is a package kept back with IgnorePkg because one version broke something here: while the
installed one is older than "skip", a waiting version newer than "skip" always raises a notice.
"""
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))   # repo root: atom package
from atom import util  # noqa: E402

STATE = util.STATE
NOTICE = STATE / "cachy-update.json"            # (update.json is the Atom updater's)
DIR = STATE / "update-check"
REPORT = DIR / "report.md"
STATE_FILE = DIR / "state.json"
CLAUDE = Path.home() / ".local/bin/claude"
PACMAN_LOG = Path("/var/log/pacman.log")
TIMER = "atom-plasma-update-check.timer"
TRACKER = "https://security.archlinux.org/issues/all.json"
NVD = "https://services.nvd.nist.gov/rest/json/cves/2.0?cveId="
FEEDS = (("Arch", "https://archlinux.org/feeds/news/", 5), ("CachyOS", "https://cachyos.org/rss.xml", 3))
MODES = {"scheduled": "the 20:00 check", "forced": "run by hand", "dry": "dry run"}

LEVELS = ("none", "recommended", "important", "urgent")
TITLES = {"recommended": "Cachy update recommended", "important": "Important Cachy update!",
          "urgent": "URGENT Cachy update!"}
SEVERITY = {"low": "recommended", "medium": "important", "high": "urgent", "critical": "urgent"}
CRITERIA = 2            # the grading rules' version: a change makes the next check review every update again
CVE = re.compile(r"CVE-\d{4}-\d{4,}")
NVD_MAX = 12            # CVEs checked per run (NVD without a key: 5 requests in 30 s)

# watched packages: a new upstream version of any of these always gets looked up, one lookup per family
# (named after its shortest waiting member); the first family that matches a package takes it. One
# family = one project (its lib32 and split packages), since each needs its own changelog
WATCH = (
    ("firmware", r"linux-firmware(-.+)?"),
    ("microcode", r"(amd|intel)-ucode"),
    ("LTS kernel", r"linux(-cachyos)?-lts(-headers|-nvidia-open)?"),
    ("kernel", r"linux(-cachyos)?(-headers|-nvidia-open)?"),
    ("nvidia", r"(lib32-)?nvidia-utils|(lib32-)?opencl-nvidia|nvidia-settings"),
    ("mesa", r"(lib32-)?(mesa|vulkan-radeon)"),
    ("plasma", r"kwin|plasma-workspace|plasma-desktop|kscreenlocker|plasma-login-manager|xdg-desktop-portal-kde"),
    ("qt", r"qt6-(base|declarative|wayland)"),
    ("systemd", r"(lib32-)?systemd(-libs)?"),
    ("glibc", r"(lib32-)?glibc"),
    ("openssl", r"(lib32-)?openssl"),
    ("openssh", r"openssh"),
    ("sudo", r"sudo"),
    ("polkit", r"polkit"),
    ("nss", r"(lib32-)?nss"),
    ("gnutls", r"(lib32-)?gnutls"),
    ("curl", r"(lib32-)?(curl|libcurl-(gnutls|compat))"),
    ("firefox", r"firefox"),
    ("thunderbird", r"thunderbird"),
    ("chromium", r"chromium"),
    ("electron", r"electron\d*"),
    ("webkit", r"webkit2gtk(-4\.1)?|webkitgtk-6\.0"),
    ("qtwebengine", r"qt6-webengine"),
    ("pipewire", r"(lib32-)?pipewire(-.+)?|wireplumber"),
    ("bluez", r"bluez(-libs|-utils)?"),
    ("xwayland", r"xorg-xwayland"),
    ("wine", r"wine(-cachyos.*)?|proton-cachyos.*|(lib32-)?vkd3d.*|dxvk.*"),
    ("gamescope", r"gamescope"),
    # software that opens untrusted files (media, images, archives, documents)
    ("ffmpeg", r"(lib32-)?ffmpeg"),
    ("gstreamer", r"(lib32-)?(gstreamer|gst-plugins-(base|good|bad|ugly)(-libs)?|gst-libav)"),
    ("libxml2", r"(lib32-)?libxml2"),
    ("expat", r"(lib32-)?expat"),
    ("xz", r"(lib32-)?xz"),
    ("zlib", r"(lib32-)?zlib(-ng)?"),
    ("zstd", r"(lib32-)?zstd"),
    ("libarchive", r"libarchive"),
    ("libpng", r"(lib32-)?libpng"),
    ("libtiff", r"(lib32-)?libtiff"),
    ("libwebp", r"(lib32-)?libwebp"),
    ("libjpeg", r"(lib32-)?libjpeg-turbo"),
    ("freetype", r"(lib32-)?freetype2"),
    ("librsvg", r"(lib32-)?librsvg"),
    ("poppler", r"poppler(-.+)?"),
    ("imagemagick", r"imagemagick"),
    ("graphicsmagick", r"graphicsmagick"),
    ("sqlite", r"(lib32-)?sqlite"),
    ("glib", r"(lib32-)?glib2"),
    # interpreters, tools and services that touch the network or other people's code
    ("python", r"python"),
    ("nodejs", r"nodejs(-lts-.+)?"),
    ("git", r"git"),
    ("gnupg", r"gnupg"),
    ("libgcrypt", r"(lib32-)?libgcrypt"),
    ("flatpak", r"flatpak"),
    ("bubblewrap", r"bubblewrap"),
    ("bind", r"bind"),
    ("libssh", r"(lib32-)?libssh2?"),
    ("networkmanager", r"networkmanager"),
    ("wpa_supplicant", r"wpa_supplicant"),
    ("avahi", r"(lib32-)?avahi"),
    ("cups", r"(lib32-)?(lib)?cups"),
    ("samba", r"samba|(lib32-)?smbclient"),
    ("pam", r"(lib32-)?pam"),
    ("shadow", r"shadow"),
    ("util-linux", r"(lib32-)?util-linux(-libs)?"),
    ("cryptsetup", r"cryptsetup"),
    ("vim", r"vim(-runtime)?|gvim"),
)

# CachyOS kernels carry the same upstream versions as Arch's, so the tracker's kernel advisories apply
ALIASES = {"linux": ("linux-cachyos",), "linux-lts": ("linux-cachyos-lts",)}

PROMPT = """You are Atom Plasma's update check, running unattended on the user's PC (Thorfinn, CachyOS).
Your memory file describes the machine and what has been going on with it. Today is {date}.
You only advise: nothing gets installed by you.
{scope}

Updates to judge, as "name old -> new". (AUR) marks AUR packages; [rebuild] marks the same upstream
version rebuilt or repackaged (only the pkgrel changed):
{updates}
{seen}
The backlog (context only: the code reminds the user about it itself, don't grade it): {backlog}

Arch security tracker advisories that these updates fix:
{security}
(The tracker is sparse and slow: few recent CVEs ever reach it. "none" is NOT evidence that an update
carries no security fix.)

Recent Arch and CachyOS news (manual interventions are announced here):
{news}

Held back on purpose (IgnorePkg in /etc/pacman.conf) because one version broke something here,
as "name: installed, skipped version, why":
{holds}

MUST CHECK: watched packages with a new upstream version, and held packages past their skipped version.
Before you decide, look up each line with WebSearch and WebFetch: its release notes or changelog for the
versions shown AND its security advisories (the project's security page, or a search for "<project>
<new version> CVE"; the project's own pages and distro security trackers beat news sites). Give each
line ONE entry in `checked`, named after its first package (the packages after "with" share it), with
the URL you used as its source. Every line needs its own lookup: a line without a source counts as not
checked, and you get asked again.
{must}

Grade the updates to judge with ONE level, the highest that applies:
- urgent: a security fix (a CVE or a vendor security advisory) rated high or critical (CVSS 7.0 or
  more) in software this PC runs or exposes, or any fix for a hole exploited in the wild.
- important: a medium-severity security fix in such software; a fix for a serious bug that hits this
  machine (crashes, data loss, broken boot, display, input, audio or network, or the NVIDIA, KWin or
  Plasma problems your memory mentions); a held package waiting at a version NEWER than the one
  skipped: say in the message whether its release notes fix the problem, and in the caveat that its
  IgnorePkg line has to come out of /etc/pacman.conf first (a held package waiting at the skipped
  version doesn't count).
- recommended: worth installing this week but not pressing: a low-severity security fix, a notable bug
  fix for this hardware or for what the user runs (kernel, NVIDIA, mesa, Plasma, Wine/Proton, browsers,
  games), or a big, measured performance gain for this hardware or for gaming (not a "may be faster").
- none: routine bumps, rebuilds, small fixes and new features, and anything you can't back with a
  changelog or an advisory after looking.
When in doubt after looking, pick the lower level. Beyond the MUST CHECK list, look things up only for
updates that could plausibly reach a level, above all software that faces the network or opens files
from elsewhere (browsers, mail and chat apps, media and image libraries, archive tools, servers).

List in `security` every CVE that a waiting update fixes (the new version fixes it, the installed one is
affected), one entry each. The code checks each one against NVD (its CVSS score) and CISA's list of
holes exploited in the wild, and that check sets the level for security fixes, so give exact CVE ids
you saw in a source, never guessed ones. A release that "fixes 12 security bugs" names its CVEs in its
advisory: list the high and critical ones first (at most 15 entries).

If it reaches a level, also say whether installing it needs care (an Arch or CachyOS news manual
intervention, the plugin rebuild your memory describes for Plasma upgrades, a known regression).

Reply with:
- level: none, recommended, important or urgent
- message: unless none, what it is and why it matters to this user, in plain words and at most
  130 characters (it is shown under the desktop clock), e.g. "OpenSSL 3.6.2 fixes a high-severity
  remote hole, and KWin 6.8.1 fixes the stuck cursor in Wayland games." Empty when none.
- packages: the waiting package names behind the level; empty when none
- caveat: one short sentence about the care installing it needs, or ""
- security: one entry per CVE fixed: cve (e.g. CVE-2026-12345), package (the waiting package name),
  severity (low, medium, high or critical, as the advisory rates it), exploited (true only when a source
  says it is exploited in the wild), source (the URL). Empty when you found none.
- checked: one entry per MUST CHECK line: name (its first package name, exactly as listed), finding
  (one sentence: what changed that matters on this PC, or that nothing qualifies), source (the URL you
  used; "" when you found nothing, and then say in finding where you looked)
- report: markdown for the user: the verdict and your reasoning, with source links. The checked list,
  the security list, the lookups you made and the update list are added to it for you: don't repeat them.
"""

NUDGE = """
Your previous answer to this made no web lookups. Look up every MUST CHECK item before you answer.
"""

FOLLOW_UP = """
Your previous answer left these MUST CHECK lines without a source, after only {lookups} lookups for {must}
lines. A line without a source counts as not checked. Look up EACH of them now (its release notes or
changelog AND its security advisories), then answer again for the whole set: keep what you found before,
add what you find now, and grade again.
{lines}

Your previous answer, for reference:
{previous}
"""


def settings():
    cfg = util.settings().get("update_check") or {}
    return {"model": cfg.get("model", "sonnet"), "holds": cfg.get("holds") or {},
            "backlog_days": int(cfg.get("backlog_days", 10)), "stale_days": int(cfg.get("stale_days", 30)),
            "backlog_count": int(cfg.get("backlog_count", 200))}


load = util.load_json


def save(path, data):
    util.save_json(path, data, indent=1)


def log(*a):
    print(*a, flush=True)


def today():
    return time.strftime("%Y-%m-%d")


def vercmp(a, b):
    return int(subprocess.run(["vercmp", a, b], capture_output=True, text=True).stdout.strip() or 0)


def upstream(version):
    """'1:6.8.1-2.1' -> '1:6.8.1': the version without its pkgrel (the part after pacman's last '-')."""
    return version.rpartition("-")[0] or version


def rebuild(old, new):
    """Only the pkgrel moved: the same upstream code, rebuilt or repackaged."""
    return upstream(old) == upstream(new)


def rank(level):
    return LEVELS.index(level) if level in LEVELS else 0


def highest(*levels):
    return max(levels, key=rank, default="none")


def level_of(verdict):
    """A verdict's level (older verdicts carried `important: true|false`)."""
    if verdict.get("level") in LEVELS:
        return verdict["level"]
    return "important" if verdict.get("important") else "none"


# ---------- what's waiting ----------
def pending():
    """{name: (old, new, source)}, or None when the repos can't be reached."""
    out = {}
    r = subprocess.run(["checkupdates", "--nocolor"], capture_output=True, text=True)
    if r.returncode not in (0, 2):                  # 2 = nothing to update
        log("checkupdates failed:", r.stderr.strip())
        return None
    a = subprocess.run(["paru", "-Qua", "--color", "never"], capture_output=True, text=True)
    for text, src in ((r.stdout, "repo"), (a.stdout, "aur")):
        for line in text.splitlines():
            m = re.match(r"(\S+) (\S+) -> (\S+)", line.strip())
            if m:
                out[m[1]] = (m[2], m[3], src)
    return out


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "atom-plasma-update-check"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def advisories(groups, ups):
    """The Arch security tracker groups that the waiting updates fix, as
    [{package, group, severity, type, fixed, upstream, issues}]."""
    hits = []
    for g in groups:
        fixed = g.get("fixed")
        if not fixed or g.get("status") not in ("Fixed", "Vulnerable"):
            continue
        for p in g.get("packages", []):
            for name in (p, *ALIASES.get(p, ())):
                if name in ups:
                    old, new, _ = ups[name]
                    if vercmp(old, fixed) < 0 <= vercmp(new, fixed):
                        hits.append({"package": name, "group": g["name"], "severity": g.get("severity") or "Unknown",
                                     "type": g.get("type"), "fixed": fixed, "upstream": p,
                                     "issues": g.get("issues", [])[:6]})
    return hits


def advisory_line(h):
    return (f"- {h['package']}: {h['group']}, severity {h['severity']}, {h['type']}, fixed in {h['fixed']} "
            f"({h['upstream']}), {', '.join(h['issues'])}")


def security(ups):
    """(tracker hits, prompt text); the hits are [] when the tracker can't be reached."""
    try:
        groups = json.loads(get(TRACKER))
    except Exception as e:                          # the tracker is only a hint
        return [], f"(security tracker unreachable: {e})"
    hits = advisories(groups, ups)
    return hits, "\n".join(advisory_line(h) for h in hits) or "none"


def news():
    items = []
    for name, url, count in FEEDS:
        try:
            root = ET.fromstring(get(url))
        except Exception as e:
            items.append(f"- ({name} news unreachable: {e})")
            continue
        for it in list(root.iter("item"))[:count]:
            items.append(f"- {name}, {it.findtext('pubDate', '')[:16]}: {it.findtext('title', '')} "
                         f"({it.findtext('link', '')})")
    return "\n".join(items) or "none"


def installed(pkgs):
    """{name: version} of the given packages that are installed."""
    r = subprocess.run(["pacman", "-Q", *pkgs], capture_output=True, text=True)
    return dict(line.split()[:2] for line in r.stdout.splitlines() if len(line.split()) >= 2)


def active_holds(holds):
    """The holds still in force, with the installed version added: once a version past the skipped
    one is in, the hold has done its job."""
    have = installed(holds) if holds else {}
    return {p: dict(h, have=have[p]) for p, h in holds.items() if p in have and vercmp(have[p], h["skip"]) < 0}


def family(name):
    """The WATCH family a package belongs to, or None."""
    return next((f for f, pattern in WATCH if re.fullmatch(pattern, name)), None)


def must_check(ups, holds):
    """What Claude has to look up, as [(name, prompt line)]: each watched family with a new upstream
    version waiting, then each held package waiting past its skipped version."""
    families = {}
    for name, (old, new, _) in sorted(ups.items()):
        if not rebuild(old, new) and family(name):
            families.setdefault(family(name), []).append(name)
    out = []
    for label, _ in WATCH:
        if label in families:
            names = families[label]
            lead = min(names, key=lambda n: (len(n), n))
            rest = ", ".join(n for n in names if n != lead)
            out.append((lead, f"- {lead} {ups[lead][0]} -> {ups[lead][1]} ({label}" +
                        (f"; with {rest})" if rest else ")")))
    watched = {n for names in families.values() for n in names}
    for p, h in sorted(holds.items()):
        if p in ups and p not in watched and vercmp(ups[p][1], h["skip"]) > 0:
            out.append((p, f"- {p} {h['have']} -> {ups[p][1]} (held: skipped {h['skip']}; {h.get('why', '')})"))
    return out


# ---------- the backlog (pacman.log) ----------
def _when(stamp):
    try:
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except ValueError:
        return None


def history(text):
    """From pacman.log's text: (when the last full update that upgraded something started, epoch or
    None; the packages installed or upgraded on their own after a later database sync, i.e. a partial
    upgrade, in order)."""
    last_full = full = synced = None
    partial = []
    for line in text.splitlines():
        m = re.match(r"\[([^\]]+)\] \[(PACMAN|ALPM)\] (.*)", line)
        t = m and _when(m[1])
        if not t:
            continue
        what = m[3]
        if m[2] == "PACMAN":
            if what.startswith("Running "):
                full = None
            elif what == "starting full system upgrade":
                full = t
            elif what == "synchronizing package lists":
                synced = t
            continue
        p = re.match(r"(installed|upgraded) (\S+) ", what)
        if not p:
            continue
        if full:
            last_full, partial = full, []
        elif synced and (last_full is None or synced > last_full) and p[2] not in partial:
            partial.append(p[2])
    return last_full, partial


def read_history():
    try:
        return history(PACMAN_LOG.read_text(errors="replace"))
    except OSError:
        return None, []


def backlog_reason(last_full, partial, waiting, now, cfg):
    """The backlog as a notice reason, or None: how long since the last full update, how much waits,
    and whether something went in on its own against newer repos (a partial upgrade, which Arch
    doesn't support)."""
    if not waiting:
        return None
    days = int((now - last_full) // 86400) if last_full else None
    if days is not None and days >= cfg["stale_days"]:
        level = "important"
    elif (days is not None and days >= cfg["backlog_days"]) or waiting >= cfg["backlog_count"] or partial:
        level = "recommended"
    else:
        return None
    msg = (f"{days} days since your last full update, {waiting} updates waiting" if days is not None
           else f"{waiting} updates waiting")
    if partial:                                     # the last one in is the one asked for (deps go first)
        names = ", ".join(partial[::-1][:2]) + (" and more" if len(partial) > 2 else "")
        msg += f"; {names} went in without the rest (a partial upgrade)"
    since = int(last_full or 0)
    key = (f"backlog:{time.strftime('%Y-%m-%d', time.localtime(since)) if since else 'never'}:{level}:"
           f"{days // 7 if days is not None else waiting // 100}" + (":partial" if partial else ""))
    return {"key": key, "keys": [key], "kind": "backlog", "level": level, "msg": msg + ".", "pkgs": {},
            "caveat": "Do a full update (cachy-update), not single packages." if partial else "",
            "since": since}


def backlog_text(last_full, partial, waiting, now):
    """One line for the prompt and the report."""
    if last_full:
        days = int((now - last_full) // 86400)
        text = (f"the last full update was {time.strftime('%Y-%m-%d', time.localtime(last_full))} "
                f"({days} days ago), {waiting} updates waiting")
    else:
        text = f"no full update in pacman.log, {waiting} updates waiting"
    if partial:
        text += f"; installed since against newer repos, without the rest: {', '.join(partial[:8])}"
    return text + "."


# ---------- grading ----------
def apply_holds(verdict, ups, holds):
    """Make sure a held package's next version raises the notice (at least important) even if Claude
    didn't flag it."""
    fresh = {p: ups[p][1] for p, h in holds.items() if p in ups and vercmp(ups[p][1], h["skip"]) > 0}
    flagged = verdict.get("packages", []) if level_of(verdict) != "none" else []
    missed = [p for p in fresh if p not in flagged]
    if not missed:
        return verdict
    note = "; ".join(f"{p} {fresh[p]} is out, past the {holds[p]['skip']} you skipped" for p in missed)
    if flagged and verdict.get("message"):
        verdict["message"] += f" Also: {note}."
        verdict["packages"] = flagged + missed
    else:
        verdict.update(message=note[0].upper() + note[1:] + ".", packages=missed)
    verdict["level"] = highest(level_of(verdict), "important")
    verdict["caveat"] = verdict.get("caveat") or "Remove its IgnorePkg line from /etc/pacman.conf to install it."
    verdict["report"] = verdict.get("report", "") + f"\n\nHeld package with a newer version: {note}."
    return verdict


def claimed_cves(verdict, names):
    """The security entries worth checking: a real-looking CVE id, a waiting package, a source; one per id."""
    out, seen = [], set()
    for s in verdict.get("security") or []:
        cve = str(s.get("cve", "")).strip().upper()
        if CVE.fullmatch(cve) and s.get("package") in names and str(s.get("source", "")).strip() and cve not in seen:
            seen.add(cve)
            out.append(dict(s, cve=cve, severity=str(s.get("severity", "")).lower()))
    return out


def nvd_record(data):
    """NVD's answer for one CVE -> {found, score, severity, kev}."""
    vulns = data.get("vulnerabilities") or []
    if not vulns:
        return {"found": False}
    c = vulns[0].get("cve", {})
    score = severity = None
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30"):
        metrics = c.get("metrics", {}).get(key) or []
        m = next((m for m in metrics if m.get("type") == "Primary"), metrics[0] if metrics else None)
        if m:
            score = m.get("cvssData", {}).get("baseScore")
            severity = (m.get("cvssData", {}).get("baseSeverity") or "").lower() or None
            break
    return {"found": True, "score": score, "severity": severity, "kev": bool(c.get("cisaExploitAdd"))}


def nvd(cves):
    """{cve: record or None (couldn't ask)} for the first NVD_MAX ids, best effort."""
    out = {}
    for i, cve in enumerate(cves[:NVD_MAX]):
        if i:
            time.sleep(6.5)                         # NVD's limit without an API key
        try:
            out[cve] = nvd_record(json.loads(get(NVD + cve, timeout=20)))
        except Exception as e:
            log(f"NVD: {cve}: {e}")
            out[cve] = None
    return out


def grade(verdict, ups, tracker, checked):
    """The final level, from Claude's proposal, the security fixes (NVD's word over Claude's), the
    tracker's severities and the holds (apply_holds ran first). URGENT needs a security fix behind it.
    Adds `level`, `security` (each with its own `level` and `basis`) and `why` (notes for the report)."""
    proposed = level_of(verdict)
    sec = []
    for s in claimed_cves(verdict, ups):
        info = checked.get(s["cve"])
        severity, exploited, basis = s["severity"], bool(s.get("exploited")), "Claude's source"
        if info and info.get("found"):
            exploited = exploited or info["kev"]
            if info.get("severity"):
                severity, basis = info["severity"], f"NVD {info['score']}"
            else:
                basis = "NVD has no score yet"
            if info["kev"]:
                basis += ", CISA: exploited"
        elif info:                                  # NVD answered but doesn't know it
            severity = "medium" if SEVERITY.get(severity) == "urgent" else severity
            basis = "not in NVD (capped at medium)"
        lvl = "urgent" if exploited else SEVERITY.get(severity, "recommended")
        sec.append(dict(s, severity=severity, exploited=exploited, level=lvl, basis=basis))
    floors = [s["level"] for s in sec]
    floors += [SEVERITY.get(h["severity"].lower(), "recommended") for h in tracker if h["package"] in ups]
    secure = highest(*floors) if floors else "none"
    why = []
    capped = proposed
    if proposed == "urgent" and secure != "urgent":
        capped = "important"
        why.append("Claude proposed urgent, but no high-severity security fix backs it: important.")
    level = highest(capped, secure)
    if rank(secure) > rank(capped):
        why.append(f"The security fixes raise it to {level}.")
    pkgs = list(verdict.get("packages") or [])
    for p in [s["package"] for s in sec if rank(s["level"]) >= rank("important")] + \
             [h["package"] for h in tracker if h["package"] in ups and rank(SEVERITY.get(h["severity"].lower(), "none")) >= rank("important")]:
        if p not in pkgs:
            pkgs.append(p)
    msg = verdict.get("message") or ""
    if rank(secure) > rank(capped) or (level != "none" and not msg):
        top = [s for s in sec if s["level"] == secure] or sec
        named = {}
        for s in top:
            named.setdefault(s["package"], []).append(s)
        bits = [f"{p} {upstream(ups[p][1]).rpartition(':')[2]} ({len(v)} CVE{'s' if len(v) > 1 else ''}, "
                f"{max((x['severity'] for x in v), key=lambda x: rank(SEVERITY.get(x, 'none')))}"
                f"{', exploited' if any(x['exploited'] for x in v) else ''})" for p, v in list(named.items())[:3]]
        lead = ("Security fixes waiting: " + ", ".join(bits) + ".") if bits else \
            "Security fixes waiting (Arch security tracker): " + ", ".join(dict.fromkeys(
                h["package"] for h in tracker if h["package"] in ups)) + "."
        msg = lead + (" " + msg if msg and len(lead) + len(msg) < 200 else "")
    return dict(verdict, level=level, message=msg if level != "none" else "", packages=pkgs if level != "none" else [],
                security=sec, why=why, proposed=proposed)


# ---------- asking Claude ----------
def update_line(name, update):
    old, new, src = update
    return f"{name} {old} -> {new}" + (" (AUR)" if src == "aur" else "") + (" [rebuild]" if rebuild(old, new) else "")


def build_prompt(ups, new, holds, security_text, news_text, date, backlog="unknown."):
    """(prompt, must-check items) for the updates in `new` (names), with the rest of `ups` as context."""
    must = must_check({n: ups[n] for n in new}, holds)
    seen = sorted(set(ups) - set(new))
    scope = ("This is a full review of every waiting update." if not seen else
             f"This is the daily check: {len(new)} of the {len(ups)} waiting updates are new since the last "
             "check, and only those are yours to judge. The others were reviewed in an earlier check.")
    held = [f"- {p}: {h['have']}, skipped {h['skip']}, {h.get('why', '')}" for p, h in sorted(holds.items())]
    prompt = PROMPT.format(
        date=date, scope=scope,
        updates="\n".join(update_line(n, ups[n]) for n in sorted(new)),
        seen=(f"\nAlso waiting, reviewed in an earlier check (context only: don't judge them again):\n"
              f"{', '.join(f'{n} {ups[n][1]}' for n in seen)}\n" if seen else ""),
        backlog=backlog, security=security_text, news=news_text, holds="\n".join(held) or "none",
        must="\n".join(line for _, line in must) or "(nothing: no watched package has a new upstream version)")
    return prompt, must


def schema(names):
    return {
        "type": "object",
        "properties": {
            "level": {"type": "string", "enum": list(LEVELS)},
            "message": {"type": "string"},
            "packages": {"type": "array", "items": {"type": "string", "enum": sorted(names)}},
            "caveat": {"type": "string"},
            "security": {"type": "array", "items": {
                "type": "object",
                "properties": {"cve": {"type": "string"}, "package": {"type": "string", "enum": sorted(names)},
                               "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                               "exploited": {"type": "boolean"}, "source": {"type": "string"}},
                "required": ["cve", "package", "severity", "exploited", "source"]}},
            "checked": {"type": "array", "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "finding": {"type": "string"},
                               "source": {"type": "string"}},
                "required": ["name", "finding", "source"]}},
            "report": {"type": "string"},
        },
        "required": ["level", "message", "packages", "caveat", "security", "checked", "report"],
    }


def lookups(events):
    """The web lookups a run really made, from its event stream: ["search: ...", "fetch: ..."]."""
    out = []
    for e in events:
        if e.get("type") != "assistant":
            continue
        for b in e.get("message", {}).get("content", []):
            if b.get("type") == "tool_use" and b.get("name") == "WebSearch":
                out.append(f"search: {b.get('input', {}).get('query', '')}")
            elif b.get("type") == "tool_use" and b.get("name") == "WebFetch":
                out.append(f"fetch: {b.get('input', {}).get('url', '')}")
    return out


def run_claude(prompt, model, names):
    """One headless Claude Code run: (verdict, lookups made, its result event)."""
    env = dict(os.environ, PATH=f"{CLAUDE.parent}:{os.environ.get('PATH', '/usr/bin:/bin')}")
    # web tools only, nothing else (no shell, no file edits, no MCP connectors); the prompt goes in on
    # stdin; run from its own folder so no project's files come along; the event stream shows the lookups;
    # no hooks, so Clawd doesn't act out a conversation the user never had
    cmd = [str(CLAUDE), "-p", "--model", model, "--output-format", "stream-json", "--verbose",
           "--json-schema", json.dumps(schema(names)), "--tools", "WebSearch,WebFetch",
           "--allowedTools", "WebSearch", "WebFetch", "--permission-mode", "dontAsk",
           "--strict-mcp-config", "--no-session-persistence", "--settings", '{"disableAllHooks": true}']
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=DIR, env=env, timeout=1800)
    (DIR / "last-output.jsonl").write_text(r.stdout)
    events = []
    for line in r.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    if r.returncode != 0 or not result or result.get("is_error"):
        raise RuntimeError(f"claude exited {r.returncode}: {(r.stderr or str(result.get('result', ''))).strip()[-500:]}")
    verdict = result.get("structured_output")
    if verdict is None:                             # fall back to the text answer
        text = re.sub(r"^```(json)?|```$", "", (result.get("result") or "").strip(), flags=re.M)
        verdict = json.loads(text)
    return verdict, lookups(events), result


def ask_claude(prompt, must, model, names):
    """Claude's verdict and the lookups it made; a run that skipped the must-check lookups goes again once."""
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / "prompt.txt").write_text(prompt)
    verdict, found, result = run_claude(prompt, model, names)
    if must and not found:
        log("the run made no web lookups: asking once more")
        verdict, found, result = run_claude(prompt + NUDGE, model, names)
    missing = unsourced(verdict, must)
    if missing and (len(found) < len(must) or 4 * len(missing) > len(must)):   # skimmed: once more, for those
        log(f"{len(missing)} of {len(must)} must-check items have no source: asking about those")
        previous = json.dumps({k: verdict.get(k) for k in ("level", "message", "packages", "security", "checked")},
                              ensure_ascii=False)
        again, more, result = run_claude(prompt + FOLLOW_UP.format(lookups=len(found), must=len(must),
                                         lines="\n".join(missing), previous=previous), model, names)
        verdict, found = again, found + more
    log(f"{len(found)} lookups, {result.get('num_turns')} turns, {(result.get('duration_ms') or 0) / 1000:.0f} s, "
        f"${result.get('total_cost_usd') or 0:.2f}")
    return verdict, found


def folded(verdict, must):
    """Claude's checked entries, one per must-check line: entries it made for the rest of a family
    fold into its first."""
    leads = {name for name, _ in must}
    covered = {family(name) for name in leads} - {None}
    return [c for c in verdict.get("checked") or []
            if c.get("name", "").strip() in leads or family(c.get("name", "").strip()) not in covered]


def unsourced(verdict, must):
    """The must-check lines Claude gave no source for."""
    sourced = [c.get("name", "").strip() for c in folded(verdict, must) if c.get("source", "").strip()]
    return [line for name, line in must if not any(s == name or s.startswith(name + " ") for s in sourced)]


def render_report(stamp, mode, ups, new, verdict, must, found, backlog=None, reasons=()):
    """report.md: the level and why, Claude's verdict, then what the code knows: the security fixes as
    checked, the items checked, the must-check ones without a source, the lookups really made and every
    waiting update."""
    seen = set(ups) - set(new)
    checked, missing = folded(verdict, must), unsourced(verdict, must)
    level = level_of(verdict)
    out = [f"# Update check, {stamp} ({MODES[mode]})", "",
           f"{len(ups)} updates waiting" + (f", {len(new)} of them new since the last check" if seen else "") + ".",
           ""]
    out.append(f"**Level: {TITLES[level] if level != 'none' else 'nothing to flag'}**" +
               (f" ({verdict['message']})" if level != "none" and verdict.get("message") else ""))
    out += [f"- {w}" for w in verdict.get("why") or []]
    if backlog:
        out.append(f"- Backlog: {backlog}")
    out += [f"- Also open: {r['msg']} ({r['level']})" for r in reasons]
    out += ["", verdict.get("report", "").strip(), ""]
    if verdict.get("security"):
        out += ["## Security fixes", ""]
        out += [f"- **{s['cve']}** ({s['package']}): {s['severity']}" + (", exploited in the wild" if s["exploited"] else "")
                + f" -> {s['level']} ({s['basis']}; [source]({s['source']}))" for s in verdict["security"]]
        out.append("")
    if checked:
        out += ["## Checked", ""]
        out += [f"- **{c.get('name', '')}**: {c.get('finding', '')}" +
                (f" ([source]({c['source']}))" if c.get("source") else " (no source)") for c in checked]
        out.append("")
    if missing:
        out += ["## Must-check items with no source", ""] + missing + [""]
    out += ["## Lookups made", ""]
    out += [f"- {x}" for x in found] or ["- none" + (": the verdict rests on the package list alone." if must else ".")]
    out += ["", "## Updates waiting", ""]
    out += [f"- {update_line(n, ups[n])}" + (" (new)" if seen and n in new else "") for n in sorted(ups)]
    return "\n".join(out) + "\n"


# ---------- the notice ----------
def notice_keys(message, pkgs):
    """What a notice is about, so it never repeats: name=upstream version per flagged package (a rebuild
    of the same version is no news), or the message itself when it names no waiting package."""
    return {f"{p}={upstream(v)}" for p, v in pkgs.items()} or {"msg:" + hashlib.sha1(message.encode()).hexdigest()[:12]}


def _told_entry(k):
    """'name=ver-rel@level' -> ('name=ver', level); entries without a level are from before levels
    (they were all important)."""
    k, _, lvl = k.partition("@")
    if "=" in k:
        name, _, ver = k.partition("=")
        k = f"{name}={upstream(ver)}"
    return k, lvl or "important"


def told(state):
    """The keys notified so far (older entries carry the whole version, name=pkgver-pkgrel)."""
    return {_told_entry(k)[0] for k in state.get("notified", [])}


def told_levels(state):
    """{key: the highest level it was notified at}."""
    out = {}
    for entry in state.get("notified", []):
        k, lvl = _told_entry(entry)
        out[k] = highest(out.get(k, "none"), lvl)
    return out


def verdict_reason(verdict, ups, now):
    """A graded verdict as a notice reason, or None."""
    level = level_of(verdict)
    if level == "none" or not verdict.get("message"):
        return None
    pkgs = {p: ups[p][1] for p in verdict.get("packages", []) if p in ups}
    keys = sorted(notice_keys(verdict["message"], pkgs))
    return {"key": "|".join(keys), "keys": keys, "kind": "verdict", "level": level, "msg": verdict["message"],
            "pkgs": pkgs, "caveat": verdict.get("caveat", ""), "since": now}


def reasons_of(notice):
    """A notice's reasons (one from before levels becomes a single important one)."""
    if not notice:
        return []
    if "reasons" in notice:
        return list(notice["reasons"])
    keys = sorted(notice_keys(notice.get("msg", ""), notice.get("pkgs") or {}))
    return [{"key": "|".join(keys), "keys": keys, "kind": "verdict", "level": notice.get("level", "important"),
             "msg": notice.get("msg", ""), "pkgs": notice.get("pkgs") or {}, "caveat": notice.get("caveat", ""),
             "since": notice.get("since", 0)}]


def merge(old, incoming, state):
    """(the reasons the notice keeps, the new ones among them). The old notice's reasons stay (tidy puts
    away settled ones) except its backlog, which is re-measured every check; a reason that was already
    notified at its level (and then put away by the user) doesn't come back."""
    have = {r["key"]: r for r in reasons_of(old) if r.get("kind") != "backlog"}
    old_backlog = {r["key"]: r for r in reasons_of(old) if r.get("kind") == "backlog"}
    keep = []
    done = told_levels(state)
    fresh = []
    for r in incoming:
        if r["key"] in have:
            if rank(r["level"]) > rank(have[r["key"]]["level"]):     # the same versions, graded higher now
                del have[r["key"]]
                fresh.append(r)
            continue
        if r["key"] in old_backlog:
            keep.append(old_backlog[r["key"]])
        elif any(rank(done.get(k, "none")) < rank(r["level"]) for k in r["keys"]):
            fresh.append(r)
    # an old reason whose packages a new one covers (the same versions) says nothing more
    covered = lambda r: r.get("pkgs") and any(r["pkgs"].items() <= f.get("pkgs", {}).items() for f in fresh)
    return [r for r in have.values() if not covered(r)] + keep + fresh, fresh


def build_notice(reasons, old, unack, now):
    """The notice file's content for these reasons (None when there are none): the highest level leads."""
    if not reasons:
        return None
    reasons = sorted(reasons, key=lambda r: (-rank(r["level"]), r.get("since", 0)))
    lead = reasons[0]
    fresh = unack or not old
    return {"id": now if fresh else old.get("id", now), "level": lead["level"], "title": TITLES[lead["level"]],
            "msg": lead["msg"][:200], "more": [r["msg"][:200] for r in reasons[1:]],
            "caveat": " ".join(dict.fromkeys(r["caveat"] for r in reasons if r.get("caveat"))),
            "pkgs": {p: v for r in reasons for p, v in (r.get("pkgs") or {}).items()},
            "reasons": reasons, "report": str(REPORT),
            "since": now if fresh else old.get("since", now), "ack": 0 if fresh else old.get("ack", 0)}


def write_notice(reasons, old, unack):
    n = build_notice(reasons, old, unack, int(time.time()))
    if n is None:
        if old:
            NOTICE.unlink(missing_ok=True)
        return
    if n != old:
        save(NOTICE, n)


def refresh_notice(state, incoming):
    """Bring the notice up to date with this check's reasons; a new one raises it again and, from
    important up, sends a notification (a lasting one when urgent)."""
    old = load(NOTICE) or None
    reasons, fresh = merge(old, incoming, state)
    write_notice(reasons, old, unack=bool(fresh))
    if not fresh:
        if incoming:
            log("nothing new to tell")
        return
    state["notified"] = (state.get("notified", []) + [f"{k}@{r['level']}" for r in fresh for k in r["keys"]])[-300:]
    top = max(fresh, key=lambda r: rank(r["level"]))
    log(f"notice raised ({top['level']})")
    if rank(top["level"]) < rank("important"):     # recommended: Clawd's bubble only
        return
    body = top["msg"] + (("\n" + top["caveat"]) if top.get("caveat") else "")
    subprocess.run(["notify-send", "-a", "Atom Plasma", "-i", "system-software-update",
                    "-u", "critical" if top["level"] == "urgent" else "normal",
                    "-h", "string:x-canonical-private-synchronous:rice-update", TITLES[top["level"]], body], check=False)


def settled(reason, last_full):
    """A reason is done once its packages are in, or (the backlog, and reasons naming no package) once
    a full update ran after it."""
    if reason.get("kind") != "backlog" and reason.get("pkgs"):
        return installed_all(reason["pkgs"])
    return bool(last_full and last_full > reason.get("since", 0))


# ---------- the check ----------
def check(mode):
    """One check. scheduled: judges the updates that are new since the last check (all of them when
    the grading rules changed); forced and dry: all of them (dry keeps no state, raises no notice and
    prints the report). False when it couldn't run."""
    cfg = settings()
    ups = pending()
    if ups is None:
        return False
    state = load(STATE_FILE, {})
    keys = {n: f"{n}={v[1]}" for n, v in ups.items()}
    judged = set(state.get("judged", [])) if state.get("criteria") == CRITERIA else set()
    new = sorted(n for n in ups if mode != "scheduled" or keys[n] not in judged)
    now = int(time.time())
    last_full, partial = read_history()
    back = backlog_reason(last_full, partial, len(ups), now, cfg)
    back_text = backlog_text(last_full, partial, len(ups), now)
    run = {"at": now, "mode": mode, "updates": len(ups), "new": len(new)}
    if not new:
        log(f"nothing new since the last check ({len(ups)} updates waiting, all reviewed)" if ups else "nothing to update")
        if mode != "dry":
            if not ups:
                REPORT.write_text(f"# Update check, {time.strftime('%Y-%m-%d %H:%M')} ({MODES[mode]})\n\nNothing to update.\n")
            state.update(judged=sorted(keys.values()), last_run=run, criteria=CRITERIA)
            refresh_notice(state, [back] if back else [])
            save(STATE_FILE, state)
        return True

    holds = active_holds(cfg["holds"])
    tracker, tracker_text = security(ups)
    prompt, must = build_prompt(ups, new, holds, tracker_text, news(), today(), back_text)
    log(f"asking Claude ({cfg['model']}) about {len(new)} of {len(ups)} updates, {len(must)} to look up")
    verdict, found = ask_claude(prompt, must, cfg["model"], list(ups))
    judging = {n: ups[n] for n in new}
    verdict = apply_holds(verdict, judging, holds)
    cves = [s["cve"] for s in claimed_cves(verdict, judging)]
    if cves:
        log(f"checking {min(len(cves), NVD_MAX)} of {len(cves)} CVEs with NVD")
    verdict = grade(verdict, judging, tracker, nvd(cves))
    log(json.dumps({k: verdict.get(k) for k in ("level", "proposed", "message", "packages", "caveat")}, ensure_ascii=False))
    reason = verdict_reason(verdict, ups, now)
    incoming = [r for r in (reason, back) if r]
    kept, _ = merge(load(NOTICE) or None, incoming, state)          # (what the notice will hold; pure)
    others = [r for r in kept if r.get("kind") != "backlog" and (not reason or r["key"] != reason["key"])]
    text = render_report(time.strftime("%Y-%m-%d %H:%M"), mode, ups, new, verdict, must, found, back_text, others)
    if mode == "dry":
        print(text)
        return True

    REPORT.write_text(text)
    for old in ("last_try", "verdict"):             # left by the every-2-days version
        state.pop(old, None)
    state.update(judged=sorted(keys.values()), criteria=CRITERIA,
                 last_run=dict(run, must=len(must), lookups=len(found), cves=len(verdict.get("security") or [])),
                 last_verdict={k: verdict.get(k) for k in ("level", "message", "packages", "caveat")})
    refresh_notice(state, incoming)
    save(STATE_FILE, state)
    return True


def safe_check(mode):
    try:
        return check(mode)
    except Exception as e:                          # the journal (or the terminal) gets the reason
        log(f"the check failed: {e!r}")
        return False


def mark(**changes):
    """Set (or, with None, drop) top-level keys of state.json."""
    state = load(STATE_FILE, {})
    for k, v in changes.items():
        if v is None:
            state.pop(k, None)
        else:
            state[k] = v
    save(STATE_FILE, state)


def scheduled_check():
    """The day's check; when it can't run now (Claude usage high, a failure) the hourly upkeep retries
    it until midnight."""
    if usage_peak() >= 80:                          # don't spend the user's last bit of Claude usage
        log("Claude usage is high: the check retries hourly until midnight")
        mark(retry=today())
        return True
    ok = safe_check("scheduled")
    mark(retry=None if ok else today())
    if not ok:
        log("it retries hourly until midnight")
    return ok


def tidy():
    """Put away the reasons of the notice that are settled (installed, or a full update ran)."""
    n = load(NOTICE)
    if not n:
        return
    reasons = reasons_of(n)
    last_full, _ = read_history()
    left = [r for r in reasons if not settled(r, last_full)]
    if len(left) != len(reasons):
        write_notice(left, n, unack=False)
        log("installed: " + ("notice cleared" if not left else f"{len(reasons) - len(left)} of its reasons put away"))


def installed_all(pkgs):
    """True once every flagged package is installed at the notified version or newer (or is gone)."""
    if not pkgs:
        return False
    have = installed(pkgs)
    return all(p not in have or vercmp(have[p], v) >= 0 for p, v in pkgs.items())


def usage_peak():
    """The fuller Claude usage window, % (the status line caches it; 0 when unknown or reset)."""
    u = load(Path.home() / ".cache/claude-usage.json", {})
    pct = 0
    for key in ("five_hour", "seven_day"):
        w = u.get(key) or {}
        if float(w.get("resets_at") or 0) > time.time():
            pct = max(pct, float(w.get("used_percentage") or 0))
    return pct


# ---------- for people ----------
def remind():
    sys.stdin.read()
    n = load(NOTICE)
    if not n or n.get("ack"):
        return
    more = n.get("more") or []
    ctx = (f"An Atom Plasma update notice is open (the desktop Clawd holds an \"{n.get('title', TITLES['important'])}\" bubble, "
           f"level {n.get('level', 'important')}): \"{n.get('msg', '')}\"" +
           (f" Also: {' '.join(more)}" if more else "") + (f" Caveat: {n['caveat']}" if n.get("caveat") else "") +
           f" Packages: {', '.join(n.get('pkgs', {})) or 'see the report'}. Full report with sources: {n.get('report', REPORT)}."
           " Nothing was installed. It clears itself once those packages are installed (the backlog part: after a full"
           " update); if the user dismisses it in chat, clear it with ~/.config/plasma-rice/modules/update-check/bin/update-check.py --clear.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}}))


def when(t):
    """'today 20:00' / 'yesterday 20:01' / 'Fri 23 Oct 20:00'."""
    day = time.strftime("%Y-%m-%d", time.localtime(t))
    names = {today(): "today", time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400)): "yesterday",
             time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400)): "tomorrow"}
    return f"{names.get(day) or time.strftime('%a %d %b', time.localtime(t))} {time.strftime('%H:%M', time.localtime(t))}"


def summary():
    """The plain run in a terminal: when the next check is, what the last one found, the open notice."""
    r = subprocess.run(["systemctl", "--user", "show", TIMER, "-p", "NextElapseUSecRealtime", "--value",
                        "--timestamp=unix"], capture_output=True, text=True)
    m = re.match(r"@(\d+)", r.stdout.strip())
    if m:
        left = int(m[1]) - time.time()
        nxt = f"{when(int(m[1]))} (in {int(left // 3600)} h {int(left % 3600 // 60)} min)" if left >= 3600 \
            else f"{when(int(m[1]))} (in {max(0, int(left // 60))} min)"
    else:
        nxt = f"not scheduled ({TIMER} isn't active)"
    state = load(STATE_FILE, {})
    run, v = state.get("last_run"), state.get("last_verdict") or {}
    if not run:
        last = "none yet"
    elif not run["new"]:
        last = f"{when(run['at'])}, {MODES[run['mode']]}: " + \
            (f"nothing new among {run['updates']} waiting updates" if run["updates"] else "nothing to update")
    else:
        lvl = level_of(v)
        last = (f"{when(run['at'])}, {MODES[run['mode']]}: {lvl.upper() if lvl != 'none' else 'nothing to flag'}, "
                f"{run['new']} of {run['updates']} updates reviewed, {run.get('lookups', 0)} lookups"
                + (f", {run['cves']} CVEs" if run.get("cves") else ""))
    n = load(NOTICE)
    if n:
        notice = f"{n.get('title', TITLES['important'])} \"{n.get('msg', '')}\"" + \
            (f" (+{len(n['more'])} more)" if n.get("more") else "") + (" (seen)" if n.get("ack") else "")
    else:
        notice = "none"
    last_full, partial = read_history()
    lines = [("Next check", nxt), ("Last check", last), ("Notice", notice),
             ("Backlog", backlog_text(last_full, partial, run["updates"] if run else 0, time.time())),
             ("Report", str(REPORT))]
    if state.get("retry") == today():
        lines.insert(1, ("Retrying", "today's 20:00 check didn't finish; the hourly upkeep tries again until midnight"))
    print("\n".join(f"{k:<12}{v}" for k, v in lines))
    print("\nclaupdate --force reviews every waiting update now; --help says more.")


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--remind":
        remind()
        return
    if arg == "--status":
        print(NOTICE.read_text() if NOTICE.exists() else "none")
        return
    if arg == "--clear":
        NOTICE.unlink(missing_ok=True)
        return
    if arg == "--ack":
        n = load(NOTICE)
        if n:
            n["ack"] = int(time.time())
            save(NOTICE, n)
        return
    if arg in ("-h", "--help"):
        print(__doc__)
        return
    if not arg:
        summary()
        return
    if arg not in ("--scheduled", "--tidy", "--force", "--dry-run"):
        sys.exit(f"unknown option {arg} (--help lists them)")

    DIR.mkdir(parents=True, exist_ok=True)
    lock = open(DIR / "lock", "w")
    try:                                            # the 20:00 check waits its turn; the rest give way
        fcntl.flock(lock, fcntl.LOCK_EX | (0 if arg == "--scheduled" else fcntl.LOCK_NB))
    except BlockingIOError:
        log("a check is already running")
        return
    if arg == "--dry-run":
        sys.exit(0 if safe_check("dry") else 1)
    if arg == "--force":
        sys.exit(0 if safe_check("forced") else 1)
    tidy()
    if arg == "--scheduled":
        sys.exit(0 if scheduled_check() else 1)
    retry = load(STATE_FILE, {}).get("retry")       # --tidy
    if retry == today():
        sys.exit(0 if scheduled_check() else 1)
    if retry:                                       # yesterday's: tonight's check takes over
        mark(retry=None)


if __name__ == "__main__":
    main()
