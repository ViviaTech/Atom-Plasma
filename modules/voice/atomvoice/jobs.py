"""Claude Code jobs: the real work, run headless (`claude -p`) in the background with the user's own Claude Code
setup (CLAUDE.md, notes, hooks, permissions), so it knows the machine and keeps its rules.

    investigate   --permission-mode plan: reads and runs read-only checks, reports findings and a fix
    fix           --permission-mode auto: Claude Code's classifier approves safe actions (the user's auto-mode
                  rules apply); asked for by voice, so the agent gets a spoken yes first

Each job's result is kept in ~/.local/state/rice/voice/jobs/<id>.json; when one ends, on_done(job) is called
(the agent speaks its summary and shows a notification).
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

BRIEF = """You were started by the user's voice assistant ({name}) while they are away from the keyboard (gaming,
watching something, on the couch). Nobody can answer questions or permission prompts during this run: work on your
own, and if you need the user (a sudo password, a decision, a risky step), stop and say exactly what is needed.
{mode}
End your final answer with one line that starts with "SPOKEN:" and holds a one or two sentence summary for the
voice to read aloud: plain words, no markdown, paths or code."""
MODE = {
    "investigate": "This is an investigation: find out what is going on and what would fix it. Change nothing.",
    "fix": "The user asked for this to be fixed and confirmed by voice. Fix it, check that it worked, and keep "
           "every change small and reversible.",
}


class Jobs:
    def __init__(self, on_done, name="Jarvis"):
        self.on_done = on_done
        self.name = name
        self.jobs = {}
        self.ids = itertools.count(1)
        self.lock = threading.Lock()
        (config.STATE / "jobs").mkdir(parents=True, exist_ok=True)

    def start(self, title, task, mode):
        claude = shutil.which("claude") or str(config.HOME / ".local/bin/claude")
        jid = str(next(self.ids))
        job = {"id": jid, "title": title, "task": task, "mode": mode, "status": "running", "started": time.time(),
               "result": "", "spoken": "", "session": ""}
        cmd = [claude, "-p", task, "--output-format", "json",
               "--permission-mode", "plan" if mode == "investigate" else "auto",
               "--append-system-prompt", BRIEF.format(name=self.name, mode=MODE[mode]),
               "--name", f"voice: {title}"]
        proc = subprocess.Popen(cmd, cwd=str(config.HOME), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, text=True, start_new_session=True)
        job["pid"] = proc.pid
        with self.lock:
            self.jobs[jid] = job
        threading.Thread(target=self._wait, args=(job, proc), name=f"job-{jid}", daemon=True).start()
        log.info("job %s (%s) started: %s", jid, mode, title)
        return job

    def _wait(self, job, proc):
        try:
            out, err = proc.communicate(timeout=45 * 60)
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
        job["spoken"] = spoken or (f"The job {job['title']} {job['status']}." if job["status"] != "done"
                                   else f"The job {job['title']} is finished.")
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
            lines.append(f"#{j['id']} [{j['status']}, {j['mode']}, started {age} min ago] {j['title']}"
                         + (f"\nresult: {j['result'][-1500:]}" if j["result"] else ""))
        return "\n\n".join(lines)

    def running(self):
        with self.lock:
            return [j for j in self.jobs.values() if j["status"] == "running"]
