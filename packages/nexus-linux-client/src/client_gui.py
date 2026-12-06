"""Nexus Linux Client: a GTK4-only, user-session folder setup experience.

The GTK process never runs as root. A fixed local helper handles a single
user-approved change after a separate desktop PolicyKit authorisation.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
from threading import Thread

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk

from client_core import ClientError, ClientSnapshot, probe, validate_folder

HELPER = "/usr/lib/nexus-linux-client/add_folder.py"
PKEXEC = "/usr/bin/pkexec"


def label(text: str, *, muted: bool = False) -> Gtk.Label:
    item = Gtk.Label(label=text, xalign=0)
    item.set_wrap(True)
    item.set_selectable(True)
    if muted:
        item.add_css_class("dim-label")
    return item


class ClientWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Nexus Linux Client")
        self.set_default_size(600, 640)
        self.set_size_request(440, 480)
        self.pending: str | None = None
        self.installed = False
        self.busy = False
        header = Gtk.HeaderBar()
        self.set_titlebar(header)
        self.refresh_button = Gtk.Button(label="Refresh")
        self.refresh_button.connect("clicked", self.refresh)
        header.pack_end(self.refresh_button)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_child(scroller)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        content.set_margin_top(25)
        content.set_margin_bottom(28)
        content.set_margin_start(28)
        content.set_margin_end(28)
        scroller.set_child(content)

        title = label("Protect your Linux files")
        title.add_css_class("title-1")
        content.append(title)
        content.append(label("Choose a folder here, approve the change locally, then manage backup schedules in the Nexus console.", muted=True))

        self.client_status = label("Detecting installed UrBackup client…")
        self.client_status.add_css_class("heading")
        content.append(self.client_status)
        self.server_status = label("Checking server discovery…", muted=True)
        content.append(self.server_status)
        content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        choose_head = label("1 · Choose a folder")
        choose_head.add_css_class("title-3")
        content.append(choose_head)
        content.append(label("For this first build, choose a normal, non-hidden folder inside your home directory. System paths and removable drives are not yet supported.", muted=True))
        self.choose_button = Gtk.Button(label="Choose folder…")
        self.choose_button.add_css_class("suggested-action")
        self.choose_button.set_halign(Gtk.Align.START)
        self.choose_button.connect("clicked", self.choose_folder)
        content.append(self.choose_button)
        self.chosen = label("No folder selected", muted=True)
        content.append(self.chosen)

        approval_head = label("2 · Approve on this computer")
        approval_head.add_css_class("title-3")
        content.append(approval_head)
        self.approval = Gtk.CheckButton(label="I authorise adding this folder to this computer's UrBackup file-backup list.")
        self.approval.connect("toggled", self.approval_changed)
        content.append(self.approval)
        self.add_button = Gtk.Button(label="Add folder to UrBackup")
        self.add_button.add_css_class("suggested-action")
        self.add_button.set_halign(Gtk.Align.START)
        self.add_button.connect("clicked", self.add_folder)
        content.append(self.add_button)
        self.result = label("A desktop administrator prompt will appear only when you approve a folder change.", muted=True)
        content.append(self.result)
        content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        folders_head = label("Current client backup folders")
        folders_head.add_css_class("title-3")
        content.append(folders_head)
        self.folder_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        content.append(self.folder_rows)
        content.append(label("Folders in this list are client-reported, not proof of a completed backup or restore. If no server is discovered, pair it in a later step or use official UrBackup enrolment.", muted=True))
        self._sync_buttons()
        self.refresh()

    def _sync_buttons(self):
        self.choose_button.set_sensitive(not self.busy)
        self.refresh_button.set_sensitive(not self.busy)
        self.approval.set_sensitive(self.pending is not None and not self.busy and self.installed)
        self.add_button.set_sensitive(bool(self.pending and self.approval.get_active()
                                           and self.installed and not self.busy))

    def refresh(self, *_args):
        if self.busy:
            return
        self.busy = True
        self.client_status.set_text("Checking local UrBackup client…")
        self._sync_buttons()

        def worker():
            try:
                snapshot = probe()
            except Exception:
                snapshot = ClientSnapshot(False, False, None, False, False, ())
            GLib.idle_add(self._finish_refresh, snapshot)

        Thread(target=worker, daemon=True).start()

    def _finish_refresh(self, snapshot: ClientSnapshot):
        self.busy = False
        self.installed = snapshot.installed
        self.client_status.set_text(
            "UrBackup client found" if snapshot.installed
            else "UrBackup client not installed or not trusted")
        if snapshot.backend_readable:
            if snapshot.reported_servers == 0:
                message = "Client reports no servers (servers: []). Backup scheduling is not ready."
            else:
                message = f"Client reports {snapshot.reported_servers} server(s); actual server-side backup health is unverified."
        else:
            message = "Could not read UrBackup status. Check the local service, then refresh."
        self.server_status.set_text(message)
        child = self.folder_rows.get_first_child()
        while child:
            following = child.get_next_sibling()
            self.folder_rows.remove(child)
            child = following
        if snapshot.folder_list_readable:
            entries = snapshot.folders or ("No configured folders reported",)
            for folder in entries:
                self.folder_rows.append(label("• " + folder))
        else:
            self.folder_rows.append(label("Folder list unavailable — no folder state verified."))
        self._sync_buttons()
        return False

    def choose_folder(self, *_args):
        dialog = Gtk.FileDialog(title="Choose a personal folder to back up")
        dialog.select_folder(self, None, self._folder_selected)

    def _folder_selected(self, dialog: Gtk.FileDialog, response):
        try:
            folder = dialog.select_folder_finish(response)
            path = folder.get_path()
            if path is None:
                raise ClientError("Choose a local filesystem folder.")
            validated = validate_folder(path, Path.home())
        except GLib.Error:
            return  # Cancel is not an error or approval.
        except (ClientError, OSError) as exc:
            self.pending = None
            self.chosen.set_text(str(exc))
            self.approval.set_active(False)
            self._sync_buttons()
            return
        self.pending = str(validated)
        self.chosen.set_text(self.pending)
        self.approval.set_active(False)
        self.result.set_text("Review the selected folder, then tick the approval box to continue.")
        self._sync_buttons()

    def approval_changed(self, *_args):
        self._sync_buttons()

    def add_folder(self, *_args):
        if not self.pending or not self.approval.get_active() or not self.installed or self.busy:
            return
        selected = self.pending
        try:
            validate_folder(selected, Path.home())
        except ClientError as exc:
            self.result.set_text(str(exc))
            return
        self.busy = True
        self._sync_buttons()
        self.result.set_text("Awaiting local administrator authorisation…")

        def worker():
            try:
                outcome = subprocess.run([PKEXEC, HELPER, "--path", selected],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, timeout=120, check=False)
                if outcome.returncode in (126, 127):
                    message = "Administrator approval was cancelled or is unavailable. No change confirmed."
                elif outcome.returncode != 0:
                    message = "UrBackup folder change was refused. No change confirmed."
                else:
                    payload = json.loads(outcome.stdout)
                    if payload.get("status") in ("folder_listed", "already_listed") and payload.get("folder_listed") is True:
                        message = "Folder appears in the local UrBackup list. A backup and restore are not yet verified."
                    elif payload.get("status") == "submitted_unverified":
                        message = "UrBackup accepted the request, but folder readback is unverified. Check client status before retrying."
                    else:
                        message = "Unexpected helper response. Folder state unverified; inspect the local client."
            except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
                message = "No verified result from the local helper. Inspect UrBackup before retrying."
            GLib.idle_add(self._finish_add, message)

        Thread(target=worker, daemon=True).start()

    def _finish_add(self, message: str):
        self.busy = False
        self.approval.set_active(False)
        self.result.set_text(message)
        self._sync_buttons()
        self.refresh()
        return False


class ClientApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.nexus.LinuxClient")

    def do_activate(self):
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", True)
        window = self.props.active_window
        if window is None:
            window = ClientWindow(self)
        window.present()


def main() -> int:
    return ClientApplication().run([])


if __name__ == "__main__":
    raise SystemExit(main())
