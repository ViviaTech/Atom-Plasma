"""Subagents: Claude Code run headless (`claude -p`) in the background with the user's own Claude Code setup
(CLAUDE.md, notes, hooks, permissions), so they know the machine and keep its rules.

    quick   a lookup, or finding and running one command: always Haiku at medium effort, a few minutes at most
    job     real work (debugging, building, editing, research): the model and effort the user asked for

    act=False   --permission-mode plan: reads and runs read-only checks, changes nothing
    act=True    --permission-mode auto: Claude Code's classifier approves safe actions (the user's auto-mode rules)

Each result is kept in ~/.local/state/rice/voice/jobs/<id>-<start>.json; when one ends, on_done(job) is called
(the brain tells the user the outcome in a few words).
"""
import itertools
import json
import logging
import os
import shutil
import signal
import subprocess
import threading
import time

from . import config

log = logging.getLogger("atomvoice.jobs")

BRIEF = """The user's voice assistant ({name}) started you for them. They're away from the keyboard (gaming,
watching something, on the couch) and will hear only a few spoken words about the outcome. Nobody can answer
questions or permission prompts during this run: work on your own, and if you need the user (a sudo password, a
decision, a risky step), stop and say exactly what's needed.
{mode}{where}
End your final answer with one line starting with "SPOKEN:" that holds the outcome in one short natural sentence,
the way you'd tell a friend across the room: "Ran 477, all good.", "Your public IP is 85.12.3.4.", "The build
passes now.", "I can't seem to find a command 477." Plain words only: no suggestions, next steps, markdown, paths
or code."""
MODE = {
    False: "Look only: find the answer and report it. Change nothing.",
    True: "Do what was asked, check that it worked, and keep any change small and reversible.",
}
# where a quick lookup looks first: things the user made or ran lately
WHERE = """
Things the user made recently (scripts, commands, aliases) may be in ~/.local/bin, ~/bin, the shell's rc files
(aliases and functions), the shell history, and recent AI coding sessions: Claude Code (~/.claude/projects/*/
*.jsonl), Gemini CLI (~/.gemini), Codex (~/.codex) and T3 Code (~/.t3, its `t3` CLI and its SQLite state). Be
quick: this is a lookup, not a project."""
MODELS = ("haiku", "sonnet", "opus", "fable")
EFFORTS = ("auto", "low", "medium", "high", "xhigh", "max")
TIMEOUT = {"quick": 5 * 60, "job": 2 * 60 * 60}


def command(claude, job, name="Jarvis"):
    """The `claude -p` command line for a job (quick ones always run Haiku at medium effort)."""
    quick = job["size"] == "quick"
    model = "haiku" if quick else job["model"] if job["model"] in MODELS else "sonnet"
    effort = "medium" if quick else job["effort"]
    cmd = [claude, "-p", job["task"], "--output-format", "json", "--model", model,
           "--permission-mode", "auto" if job["act"] else "plan",
           "--append-system-prompt",
           BRIEF.format(name=name, mode=MODE[bool(job["act"])], where=WHERE if quick else ""),
           "--name", f"voice: {job['title']}"]
    if effort in EFFORTS and effort != "auto":
        cmd += ["--effort", effort]
    return cmd


class Jobs:
    def __init__(self, on_done, name="Jarvis"):
        self.on_done = on_done
        self.name = name
        self.jobs = {}
        self.ids = itertools.count(1)
        self.lock = threading.Lock()
        (config.STATE / "jobs").mkdir(parents=True, exist_ok=True)

    def start(self, title, task, size="quick", act=False, model="haiku", effort="auto"):
        claude = shutil.which("claude") or str(config.HOME / ".local/bin/claude")
        jid = str(next(self.ids))
        job = {"id": jid, "title": title, "task": task, "size": size, "act": bool(act), "status": "running",
               "started": time.time(), "result": "", "spoken": "", "session": ""}
        cmd = command(claude, job | {"model": model, "effort": effort}, self.name)
        job["model"] = cmd[cmd.index("--model") + 1]
        job["effort"] = cmd[cmd.index("--effort") + 1] if "--effort" in cmd else "auto"
        proc = subprocess.Popen(cmd, cwd=str(config.HOME), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, text=True, start_new_session=True)
        job["pid"] = proc.pid
        with self.lock:
            self.jobs[jid] = job
        threading.Thread(target=self._wait, args=(job, proc), name=f"job-{jid}", daemon=True).start()
        log.info("job %s (%s, %s, %s, %s) started: %s", jid, size, job["model"], job["effort"],
                 "act" if act else "look", title)
        return job

    def _wait(self, job, proc):
        try:
            out, err = proc.communicate(timeout=TIMEOUT.get(job["size"], TIMEOUT["job"]))
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            out, err = proc.communicate()
            job["status"] = "timed out"
        if job["status"] == "running":
            try:
                res = json.loads(out)
                job["result"] = str(res.get("result") or "")
                job["session"] = str(res.get("session_id") or "")
                job["status"] = "failed" if res.get("is_error") else "done"
            except ValueError:
                job["result"] = (out or err or "").strip()[-3000:]
                job["status"] = "failed" if proc.returncode else "done"
        if job["status"] == "cancelled":
            return
        text = job["result"]
        spoken = ""
        for line in reversed(text.splitlines()):
            if line.strip().upper().startswith("SPOKEN:"):
                spoken = line.split(":", 1)[1].strip()
                break
        job["spoken"] = spoken or f"{job['title']}: {job['status']}."
        job["ended"] = time.time()
        (config.STATE / "jobs" / f"{job['id']}-{int(job['started'])}.json").write_text(json.dumps(job, indent=1))
        log.info("job %s %s", job["id"], job["status"])
        self.on_done(job)

    def cancel(self, jid):
        with self.lock:
            job = self.jobs.get(jid)
        if not job or job["status"] != "running":
            return f"no running job {jid}"
        job["status"] = "cancelled"
        try:
            os.killpg(job["pid"], signal.SIGTERM)
        except ProcessLookupError:
            pass
        return f"cancelled job {jid} ({job['title']})"

    def listing(self):
        with self.lock:
            jobs = list(self.jobs.values())
        if not jobs:
            return "no jobs yet"
        lines = []
        for j in jobs[-8:]:
            age = int((time.time() - j["started"]) / 60)
            lines.append(f"#{j['id']} [{j['status']}, {j['size']} {j['model']}, {'act' if j['act'] else 'look'}, "
                         f"started {age} min ago] {j['title']}"
                         + (f"\nresult: {j['result'][-1500:]}" if j["result"] else ""))
        return "\n\n".join(lines)

    def summary(self):
        """The latest jobs, as state.json shows them."""
        with self.lock:
            jobs = list(self.jobs.values())[-6:]
        return [{k: j.get(k) for k in ("id", "title", "size", "model", "act", "status")} for j in jobs]

    def running(self):
        with self.lock:
            return [j for j in self.jobs.values() if j["status"] == "running"]
