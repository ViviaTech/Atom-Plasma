#!/usr/bin/env python3
"""Atom Plasma's display watcher: when screens are plugged in, unplugged, moved or rescaled, it runs
`rice.py screens-changed`, so every screen gets the whole rice (atom/reconcile.py) and an odd arrangement is
offered a fix.

It sleeps until something happens: KWin rewrites ~/.config/kwinoutputconfig.json whenever the output
configuration changes, and udev reports DRM hotplugs (udevadm monitor). Events come in bursts (a monitor
waking sends several), so it waits until things have been quiet for SETTLE seconds, and never runs two
reconciles at once (a change during one queues one more). It also runs once at the start of the session,
after plasmashell is up (the screens may differ from the last session's).

It also keeps the battery saver and TV focus mode honest (bin/battery-saver.py sync, bin/tv-focus.py sync):
it watches UPower's OnBattery, so the saver ends the moment the charger comes back, and runs both syncs after
each reconcile (a refresh-rate restore that waited for the laptop screen, lid closed, or recovering desk
displays if the TV disconnects during TV focus mode) and at the session start.

Unit: systemd/atom-plasma-displayd.service. Log: journalctl --user -u atom-plasma-displayd.
"""
import subprocess
import sys
from pathlib import Path

from gi.repository import Gio, GLib

ROOT = Path(__file__).resolve().parent.parent      # (bin/..)
CONFIG = Path.home() / ".config/kwinoutputconfig.json"
SETTLE = 2.5            # seconds of quiet before reconciling
START_WAIT = 90         # seconds to wait for plasmashell at the start


class Watcher:
    def __init__(self):
        self.timer = 0
        self.running = None
        self.again = False
        self.loop = GLib.MainLoop()

    def poke(self, why):
        print("change:", why, flush=True)
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(int(SETTLE * 1000), self.fire)

    def fire(self):
        self.timer = 0
        if self.running and self.running.poll() is None:
            self.again = True
            return False
        print("reconciling", flush=True)
        self.running = subprocess.Popen([sys.executable, str(ROOT / "rice.py"), "screens-changed"])
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, self.running.pid, self.done)
        return False

    def done(self, pid, status):
        print("reconciled" if status == 0 else f"reconcile failed ({status})", flush=True)
        self.saver("after reconcile")
        self.tv_focus("after reconcile")
        if self.again:
            self.again = False
            self.poke("changes during the last run")

    # ------------------------------------------------------------ sources
    def watch_config(self):
        self.monitor = Gio.File.new_for_path(str(CONFIG)).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect("changed", lambda m, f, o, ev: ev in (
            Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.RENAMED,
            Gio.FileMonitorEvent.MOVED_IN, Gio.FileMonitorEvent.CREATED) and self.poke("kwinoutputconfig.json"))

    def watch_udev(self):
        self.udev = subprocess.Popen(["udevadm", "monitor", "--udev", "--subsystem-match=drm"],
                                     stdout=subprocess.PIPE, text=True, bufsize=1)
        GLib.io_add_watch(self.udev.stdout, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, self.udev_line)

    def udev_line(self, src, cond):
        if cond & GLib.IO_HUP:
            print("udevadm monitor ended", flush=True)
            self.loop.quit()        # systemd restarts the service
            return False
        line = src.readline()
        if " change " in line or " add " in line or " remove " in line:
            self.poke("udev " + line.split()[-2] if len(line.split()) > 1 else "udev")
        return True

    # ------------------------------------------------------------ the battery saver & TV focus
    def saver(self, why):
        """battery-saver.py sync, in the background (it takes its own lock; a no-op unless there is work)."""
        print("battery saver sync:", why, flush=True)
        p = subprocess.Popen([sys.executable, str(ROOT / "bin/battery-saver.py"), "sync"])
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, p.pid, lambda pid, status: None)     # (reaped, no zombie)

    def tv_focus(self, why):
        """tv-focus.py sync, in the background (recovers desk displays if the TV disconnects while active)."""
        print("tv focus sync:", why, flush=True)
        p = subprocess.Popen([sys.executable, str(ROOT / "bin/tv-focus.py"), "sync"])
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, p.pid, lambda pid, status: None)     # (reaped, no zombie)

    def watch_power(self):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error as e:
            print("no system bus, battery saver not watched:", e.message, flush=True)
            return
        self.power_bus = bus        # (kept: the subscription lives as long as the connection)

        def changed(conn, sender, path, iface, signal, params):
            name, props, _ = params.unpack()
            if name == "org.freedesktop.UPower" and "OnBattery" in props:
                self.saver("on battery" if props["OnBattery"] else "charger in")
        bus.signal_subscribe("org.freedesktop.UPower", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             "/org/freedesktop/UPower", None, Gio.DBusSignalFlags.NONE, changed)

    def at_start(self, waited=0):
        """Once plasmashell answers on D-Bus: the first reconcile of the session."""
        r = subprocess.run(["qdbus6", "org.kde.plasmashell", "/PlasmaShell"], capture_output=True)
        if r.returncode == 0 or waited >= START_WAIT:
            self.poke("session start")
            return False
        GLib.timeout_add_seconds(3, self.at_start, waited + 3)
        return False

    def run(self):
        self.watch_config()
        self.watch_udev()
        self.watch_power()
        self.at_start()
        self.loop.run()
        if self.udev.poll() is None:
            self.udev.terminate()


if __name__ == "__main__":
    Watcher().run()
