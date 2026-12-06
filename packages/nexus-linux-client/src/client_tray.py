"""Optional Linux desktop indicator, separate GTK3 process from GTK4 GUI.

Read-only status uses the installed UrBackup CLI. Backup and restore actions
open the existing authenticated GUI/console. This early build deliberately
does not launch a backup or restore without a tested confirmation workflow.
"""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
import subprocess
from threading import Thread
import webbrowser

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import AyatanaAppIndicator3 as AppIndicator, GLib, Gtk

from client_core import ClientSnapshot, probe
from tray_config import read_console_url

GUI = "/usr/bin/nexus-linux-client"
CHECK_SECONDS = 30


def user_lock() -> object | None:
    directory = Path.home() / ".cache" / "nexus-linux-client"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.is_symlink():
        return None
    filename = directory / "indicator.lock"
    if filename.is_symlink():
        return None
    fd = os.open(filename, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    return fd  # keep the lock until indicator exits


class NexusTray:
    def __init__(self):
        self.indicator = AppIndicator.Indicator.new(
            "nexus-linux-client", "network-offline-symbolic",
            AppIndicator.IndicatorCategory.APPLICATION_STATUS)
        self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        menu = Gtk.Menu()
        self.status = Gtk.MenuItem(label="Checking UrBackup client…")
        self.status.set_sensitive(False)
        menu.append(self.status)
        menu.append(Gtk.SeparatorMenuItem())
        self._action(menu, "Open Nexus Linux Client", self.open_client)
        self._action(menu, "Backup setup & folders…", self.open_client)
        self._action(menu, "Open Nexus console", self.open_console)
        self._action(menu, "Back Up Now… (confirm in console)", self.open_console)
        self._action(menu, "Browse / restore backups in console…", self.open_console)
        self._action(menu, "Check connection now", self.refresh)
        menu.append(Gtk.SeparatorMenuItem())
        self._action(menu, "Quit indicator (not UrBackup)", lambda *_: Gtk.main_quit())
        menu.show_all()
        self.indicator.set_menu(menu)
        self.refresh()
        GLib.timeout_add_seconds(CHECK_SECONDS, self.refresh)

    @staticmethod
    def _action(menu, title, callback):
        entry = Gtk.MenuItem(label=title)
        entry.connect("activate", callback)
        menu.append(entry)

    def open_client(self, *_args):
        try:
            subprocess.Popen([GUI], close_fds=True, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.status.set_label("Could not launch Nexus Linux Client")

    def open_console(self, *_args):
        url = read_console_url()
        if url is None:
            self.status.set_label("Save the HTTPS console URL in Nexus Linux Client first")
            self.open_client()
            return
        # Browser requires its normal HTTPS certificate/identity checks.
        webbrowser.open(url, new=2)

    def refresh(self, *_args):
        self.status.set_label("Checking local UrBackup status…")
        def worker():
            try:
                state = probe()
            except Exception:
                state = ClientSnapshot(False, False, None, False, False, ())
            GLib.idle_add(self._update, state)
        Thread(target=worker, daemon=True).start()
        return True

    def _update(self, state: ClientSnapshot):
        if not state.installed:
            text, icon = "UrBackup client not detected", "network-offline-symbolic"
        elif not state.backend_readable:
            text, icon = "UrBackup client status unavailable", "dialog-warning-symbolic"
        elif state.connected_reported and state.internet_status == "connected":
            text, icon = "UrBackup reports server connection", "network-transmit-receive-symbolic"
        elif state.reported_servers:
            text, icon = "UrBackup server detected · backup unverified", "dialog-warning-symbolic"
        else:
            text, icon = "No UrBackup server detected", "network-offline-symbolic"
        self.status.set_label(text)
        self.indicator.set_icon_full(icon, "Nexus Linux Client")
        return False


def main():
    handle = user_lock()
    if handle is None:
        return 0
    tray = NexusTray()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
