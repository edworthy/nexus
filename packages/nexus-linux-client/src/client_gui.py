"""Nexus Linux Client: a GTK4-only, user-session folder setup experience.

The GTK process never runs as root. A fixed local helper handles a single
user-approved change after a separate desktop PolicyKit authorisation.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
import subprocess
from threading import Thread

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk

from client_core import ClientError, ClientSnapshot, probe, validate_folder
from client_presentation import connection_presentation
from client_pair import PairError, validate_pair_request
from client_enrollment import parse_setup_code
from client_update import ClientUpdateError, check_for_update, read_update_source
from folder_report import make_local_report
from tray_config import ConfigError, read_console_url, save_console_url, autostart_enabled, set_autostart

HELPER = "/usr/lib/nexus-linux-client/add_folder.py"
PKEXEC = "/usr/bin/pkexec"
PAIR_HELPER = "/usr/lib/nexus-linux-client/pair_server.py"
UPDATE_HELPER = "/usr/lib/nexus-linux-client/update_client.py"
GLASS_CSS = "/usr/lib/nexus-linux-client/classic-glass.css"
CLIENT_VERSION = "/usr/lib/nexus-linux-client/VERSION"


def client_version() -> str:
    """Show the package identity so users can confirm a GUI upgrade."""
    try:
        value = Path(CLIENT_VERSION).read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return "development"
    import re
    return value if re.fullmatch(r"[0-9A-Za-z.+~:-]{1,48}", value) else "unknown"



def label(text: str, *, muted: bool = False, selectable: bool = False) -> Gtk.Label:
    item = Gtk.Label(label=text, xalign=0)
    item.set_wrap(True)
    # Static headings and help text must not appear as selectable highlighted widgets.
    item.set_selectable(selectable)
    if muted:
        item.add_css_class("dim-label")
    return item


def glass_card(parent: Gtk.Box, *, status: bool = False) -> Gtk.Box:
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    card.add_css_class("nexus-card")
    if status:
        card.add_css_class("nexus-status-card")
    parent.append(card)
    return card


class ClientWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Nexus Linux Client")
        self.set_default_size(780, 760)
        self.add_css_class("nexus-client")
        self.set_size_request(440, 480)
        self.pending: str | None = None
        self.installed = False
        self.busy = False
        self.enrollment_attempted = False
        self.enrollment_details = None
        self.update_busy = False
        self.update_available = False
        self.update_manifest = None
        self.pair_eligible = False
        self.pair_attempted = False
        self.last_snapshot: ClientSnapshot | None = None
        self.last_observed_at: float = 0
        header = Gtk.HeaderBar()
        self.set_titlebar(header)
        self.refresh_button = Gtk.Button(label="Refresh")
        self.refresh_button.connect("clicked", self.refresh)
        header.pack_end(self.refresh_button)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        # GTK's default vexpand is False: without it the viewport can be
        # allocated only its tiny minimum height, leaving the window blank.
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        self.scroller = scroller
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_vexpand(True)
        root.set_hexpand(True)
        root.add_css_class("nexus-root")
        self.set_child(root)
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        hero.add_css_class("nexus-banner")
        brand = label("NEXUS  /  Linux Backup Client")
        brand.add_css_class("nexus-brand")
        hero.append(brand)
        subtitle = label("Protect your files  ·  Connect  /  Choose  /  Approve")
        subtitle.add_css_class("nexus-subtitle")
        hero.append(subtitle)
        version = label("LINUX CLIENT " + client_version() + "  ·  LOCAL UI")
        version.add_css_class("nexus-version")
        self.version_label = version
        hero.append(version)
        root.append(hero)
        root.append(scroller)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        content.set_hexpand(True)
        content.set_halign(Gtk.Align.FILL)
        content.add_css_class("nexus-content")
        content.set_margin_top(0)
        content.set_margin_bottom(0)
        content.set_margin_start(0)
        content.set_margin_end(0)
        scroller.set_child(content)

        title = label("Backup setup")
        title.add_css_class("title-1")
        content.append(title)
        content.append(label("Choose a folder here, approve the change locally, then manage backup schedules in the Nexus console.", muted=True))

        status_card = glass_card(content, status=True)
        self.client_status = label("Detecting installed UrBackup client…")
        self.client_status.add_css_class("nexus-status-heading")
        status_card.append(self.client_status)
        self.server_status = label("Checking server discovery…", muted=True)
        status_card.append(self.server_status)
        self.connection_badge = label("Checking connection…")
        self.connection_badge.set_selectable(False)
        self.connection_badge.add_css_class("nexus-connection-badge")
        self.connection_badge.add_css_class("nexus-unknown")
        status_card.append(self.connection_badge)
        status_card.append(label(
            "Connection state comes from the local UrBackup client. "
            "It does not prove a completed backup or a successful restore.", muted=True))

        # Focused pages replace the previous long single-column form. The
        # status remains visible regardless of which page is selected.
        self.sections = Gtk.Stack()
        self.sections.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.sections.set_vhomogeneous(False)
        self.sections.set_hhomogeneous(True)
        switcher = Gtk.StackSwitcher()
        switcher.set_stack(self.sections)
        switcher.set_hexpand(True)
        switcher.set_halign(Gtk.Align.FILL)
        switcher.add_css_class("nexus-section-switcher")
        content.append(switcher)
        content.append(self.sections)

        connect_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        connect_page.add_css_class("nexus-page")
        folders_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        folders_page.add_css_class("nexus-page")
        companion_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        companion_page.add_css_class("nexus-page")
        self.sections.add_titled(connect_page, "connect", "1 · Connect")
        self.sections.add_titled(folders_page, "folders", "2 · Folders")
        self.sections.add_titled(companion_page, "companion", "3 · Companion")
        self.sections.set_visible_child_name("connect")
        self.sections.connect("notify::visible-child-name",
            lambda *_: scroller.get_vadjustment().set_value(0))

        self.install_card = glass_card(connect_page, status=True)
        install_head = label("Step 1 · Install the UrBackup client")
        install_head.add_css_class("title-3")
        self.install_card.append(install_head)
        self.install_card.append(label(
            "Nexus Linux Client guides the setup, but the official UrBackup client does the backup work. "
            "Install it from the UrBackup website, then return here and click Refresh.", muted=True))
        install_link = Gtk.LinkButton.new_with_label(
            "https://www.urbackup.org/download.html", "Open official UrBackup downloads")
        install_link.set_halign(Gtk.Align.START)
        self.install_card.append(install_link)

        self.enroll_card = glass_card(connect_page)
        enroll_head = label("Step 2 · Connect with a one-time Nexus code")
        enroll_head.add_css_class("title-3")
        self.enroll_card.append(enroll_head)
        self.enroll_card.append(label(
            "For a different subnet or VPN, create a one-time setup code in the Nexus console and paste it here. "
            "This computer verifies the Nexus HTTPS certificate before requesting the generated UrBackup key. "
            "The code works once and expires after 10 minutes.", muted=True))
        self.enroll_code = Gtk.PasswordEntry()
        self.enroll_code.set_show_peek_icon(True)
        self.enroll_code.set_placeholder_text("Paste one-time setup code")
        self.enroll_card.append(self.enroll_code)
        self.enroll_code_preview = label("No setup code entered", muted=True)
        self.enroll_card.append(self.enroll_code_preview)
        self.enroll_consent = Gtk.CheckButton(label=(
            "I trust this Nexus server and approve connecting this computer to the UrBackup server shown above."))
        self.enroll_consent.connect("toggled", self._sync_enrollment_button)
        self.enroll_card.append(self.enroll_consent)
        self.enroll_button = Gtk.Button(label="Set up and connect")
        self.enroll_button.add_css_class("suggested-action")
        self.enroll_button.set_halign(Gtk.Align.START)
        self.enroll_button.connect("clicked", self.enroll_server)
        self.enroll_card.append(self.enroll_button)
        self.enroll_result = label(
            "Your desktop administrator password is requested locally before UrBackup is changed.", muted=True)
        self.enroll_card.append(self.enroll_result)
        self.enroll_code.connect("changed", self._enrollment_code_changed)

        lan_card = glass_card(connect_page, status=True)
        lan_head = label("Same subnet? No client key needed.")
        lan_head.add_css_class("title-3")
        lan_card.append(lan_head)
        lan_card.append(label(
            "If this computer and Nexus are on the same subnet with UrBackup discovery enabled, UrBackup "
            "discovers the client automatically. Check that the server is running, "
            "wait about a minute, then click Refresh.", muted=True))

        pair_expander = Gtk.Expander(label="Advanced: connect with an existing UrBackup key")
        pair_expander.set_expanded(False)
        pair_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        pair_expander.set_child(pair_body)
        connect_page.append(pair_expander)

        pair_card = glass_card(pair_body)
        pair_head = label("Pair a computer outside the local network")
        pair_head.add_css_class("title-3")
        pair_card.append(pair_head)
        pair_card.append(label(
            "Use this only for UrBackup Internet mode. The key is generated on "
            "the server, not in Nexus: open the UrBackup web admin page and choose "
            "Status → Add new client → Internet client. The server service must "
            "be running first. Same subnet? Leave this section closed.", muted=True))
        pair_card.append(label("Nexus server hostname or IPv4 address"))
        self.pair_host = Gtk.Entry(placeholder_text="backup.home or 192.168.100.10")
        pair_card.append(self.pair_host)
        pair_card.append(label("UrBackup Internet client port"))
        self.pair_port = Gtk.Entry(text="55415")
        pair_card.append(self.pair_port)
        pair_card.append(label("Client name assigned on the server"))
        self.pair_name = Gtk.Entry(placeholder_text="Copy from UrBackup")
        pair_card.append(self.pair_name)
        pair_card.append(label("Server-generated UrBackup client authentication key"))
        self.pair_key = Gtk.PasswordEntry()
        self.pair_key.set_show_peek_icon(True)
        pair_card.append(self.pair_key)
        for entry in (self.pair_host, self.pair_port, self.pair_name, self.pair_key):
            entry.connect("changed", self._pair_changed)
        self.pair_consent = Gtk.CheckButton(label="I verified the server address and client credentials in the UrBackup admin screen and approve this local pairing change.")
        self.pair_consent.connect("toggled", self._sync_pair_buttons)
        pair_card.append(self.pair_consent)
        self.pair_button = Gtk.Button(label="Connect this computer")
        self.pair_button.add_css_class("suggested-action")
        self.pair_button.set_halign(Gtk.Align.START)
        self.pair_button.connect("clicked", self.pair_server)
        pair_card.append(self.pair_button)
        self.pair_result = label(
            "The connection is checked using the installed UrBackup client. "
            "Saving a setting alone does not confirm a connection.", muted=True)
        pair_card.append(self.pair_result)

        folders_card = glass_card(folders_page)
        choose_head = label("2 · Choose a folder")
        choose_head.add_css_class("title-3")
        folders_card.append(choose_head)
        folders_card.append(label("For this first build, choose a normal, non-hidden folder inside your home directory. System paths and removable drives are not yet supported.", muted=True))
        self.choose_button = Gtk.Button(label="Choose folder…")
        self.choose_button.add_css_class("suggested-action")
        self.choose_button.set_halign(Gtk.Align.START)
        self.choose_button.connect("clicked", self.choose_folder)
        folders_card.append(self.choose_button)
        self.chosen = label("No folder selected", muted=True, selectable=True)
        folders_card.append(self.chosen)

        approval_head = label("3 · Approve on this computer")
        approval_head.add_css_class("title-3")
        folders_card.append(approval_head)
        self.approval = Gtk.CheckButton(label="I authorise adding this folder to this computer's UrBackup file-backup list.")
        self.approval.connect("toggled", self.approval_changed)
        folders_card.append(self.approval)
        self.add_button = Gtk.Button(label="Add folder to UrBackup")
        self.add_button.add_css_class("suggested-action")
        self.add_button.set_halign(Gtk.Align.START)
        self.add_button.connect("clicked", self.add_folder)
        folders_card.append(self.add_button)
        self.result = label("A desktop administrator prompt will appear only when you approve a folder change.", muted=True)
        folders_card.append(self.result)

        inventory_card = glass_card(folders_page)
        folders_head = label("Current client backup folders")
        folders_head.add_css_class("title-3")
        inventory_card.append(folders_head)
        self.folder_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        inventory_card.append(self.folder_rows)
        inventory_card.append(label("Folders in this list are client-reported, not proof of a completed backup or restore. If no server is discovered, pair it in a later step or use official UrBackup enrolment.", muted=True))
        inventory_card.append(label("Client name in the Nexus UrBackup server"))
        self.report_name = Gtk.Entry(placeholder_text="Exact name shown in the Nexus console")
        inventory_card.append(self.report_name)
        self.report_button = Gtk.Button(label="Copy local folder report")
        self.report_button.set_halign(Gtk.Align.START)
        self.report_button.connect("clicked", self.copy_folder_report)
        inventory_card.append(self.report_button)
        self.report_status = label("Read-only local report for review in Computers & Backup. No credentials are included.", muted=True)
        inventory_card.append(self.report_status)

        companion_card = glass_card(companion_page)
        companion_head = label("Nexus backup companion")
        companion_head.add_css_class("title-3")
        companion_card.append(companion_head)
        companion_card.append(label("A separate tray indicator can show UrBackup connection state and open the Nexus console, backup settings or authenticated restore browser. It does not perform an unconfirmed backup or restore.", muted=True))
        companion_card.append(label("Nexus console HTTPS URL (no credentials)"))
        self.console_url = Gtk.Entry(placeholder_text="https://nexus.home")
        self.console_url.set_text(read_console_url() or "")
        companion_card.append(self.console_url)
        self.console_save = Gtk.Button(label="Save console shortcut")
        self.console_save.set_halign(Gtk.Align.START)
        self.console_save.connect("clicked", self.save_console)
        companion_card.append(self.console_save)

        update_card = glass_card(companion_page, status=True)
        update_head = label("Update Nexus Linux Client from this server")
        update_head.add_css_class("title-3")
        update_card.append(update_head)
        update_card.append(label(
            "Updates are downloaded from a Nexus server you trust. The app verifies its exact HTTPS certificate "
            "fingerprint and the DEB checksum; local administrator approval is required to install.", muted=True))
        update_card.append(label("Nexus server HTTPS address"))
        self.update_server_url = Gtk.Entry(placeholder_text="https://nexus.home:8768")
        update_card.append(self.update_server_url)
        update_card.append(label("Nexus TLS certificate SHA-256 fingerprint"))
        self.update_server_pin = Gtk.Entry(placeholder_text="AA:BB:…:FF")
        update_card.append(self.update_server_pin)
        self.update_source_consent = Gtk.CheckButton(label=(
            "I compared this address and fingerprint with the Nexus console and trust it for client updates."))
        update_card.append(self.update_source_consent)
        self.update_server_url.connect("changed", self._update_source_changed)
        self.update_server_pin.connect("changed", self._update_source_changed)
        self.trust_update_button = Gtk.Button(label="Trust this server for updates")
        self.trust_update_button.set_halign(Gtk.Align.START)
        self.trust_update_button.connect("clicked", self._trust_update_source)
        update_card.append(self.trust_update_button)
        self.update_status = label("No Nexus update server is trusted yet.", muted=True)
        update_card.append(self.update_status)
        update_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        update_card.append(update_actions)
        self.check_update_button = Gtk.Button(label="Check for updates")
        self.check_update_button.connect("clicked", self._check_server_update)
        update_actions.append(self.check_update_button)
        self.install_update_button = Gtk.Button(label="Install update…")
        self.install_update_button.add_css_class("suggested-action")
        self.install_update_button.connect("clicked", self._install_server_update)
        self.install_update_button.set_visible(False)
        update_actions.append(self.install_update_button)
        self._load_update_source()

        self.tray_launch = Gtk.Button(label="Start backup tray indicator")
        self.tray_launch.set_halign(Gtk.Align.START)
        self.tray_launch.connect("clicked", self.start_tray)
        companion_card.append(self.tray_launch)
        self.tray_autostart = Gtk.CheckButton(label="Start backup indicator when I sign in")
        self.tray_autostart.set_active(autostart_enabled())
        self.tray_autostart.connect("toggled", self.toggle_tray_autostart)
        companion_card.append(self.tray_autostart)
        self.companion_status = label("On GNOME, an AppIndicator/KStatusNotifierItem-capable shell extension may be needed to display the tray icon.", muted=True)
        companion_card.append(self.companion_status)
        self._sync_buttons()
        self.refresh()

    def _sync_buttons(self):
        self.choose_button.set_sensitive(not self.busy)
        self.refresh_button.set_sensitive(not self.busy)
        self.approval.set_sensitive(self.pending is not None and not self.busy and self.installed)
        self.add_button.set_sensitive(bool(self.pending and self.approval.get_active()
                                           and self.installed and not self.busy))
        self.install_card.set_visible(not self.installed)
        self.enroll_card.set_visible(self.installed)
        self._sync_enrollment_button()
        self._sync_update_buttons()
        self._sync_pair_buttons()
        self.report_button.set_sensitive(bool(not self.busy and self.last_snapshot
            and self.last_snapshot.folder_list_readable and self.last_snapshot.folders))

    def copy_folder_report(self, *_args):
        if self.busy or self.last_snapshot is None:
            return
        try:
            report = make_local_report(self.last_snapshot,
                self.report_name.get_text(), self.last_observed_at)
            display = Gdk.Display.get_default()
            if display is None:
                raise ClientError("Clipboard unavailable in this desktop session.")
            display.get_clipboard().set_text(report)
        except ClientError as exc:
            self.report_status.set_text(str(exc))
            return
        self.report_status.set_text("Copied a local UrBackup folder report. Paste it into the matching computer in Nexus. This report is operator supplied, not cryptographically authenticated.")

    def save_console(self, *_args):
        try:
            url = save_console_url(self.console_url.get_text())
        except ConfigError as exc:
            self.companion_status.set_text(str(exc))
            return
        self.companion_status.set_text("Saved user-approved HTTPS console: " + url
            + ". The browser will still verify its TLS certificate.")

    def toggle_tray_autostart(self, button):
        try:
            set_autostart(button.get_active())
        except ConfigError as exc:
            self.companion_status.set_text(str(exc))
            return
        self.companion_status.set_text(
            "Tray startup enabled for this user." if button.get_active()
            else "Tray startup disabled for this user.")

    def start_tray(self, *_args):
        try:
            subprocess.Popen(["/usr/bin/nexus-client-tray"], close_fds=True,
                start_new_session=True, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        except OSError:
            self.companion_status.set_text("Tray companion unavailable. Check the optional Ayatana AppIndicator dependencies.")
            return
        self.companion_status.set_text("Tray launch requested. If no icon appears, enable AppIndicator support in your desktop or open Nexus Client from the applications menu.")

    def _load_update_source(self):
        try:
            source = read_update_source()
        except ClientUpdateError as exc:
            self.update_status.set_text(str(exc))
            return
        if source:
            self.update_server_url.set_text(source["server_url"])
            self.update_server_pin.set_text(source["tls_fingerprint"])
            self.update_status.set_text("Trusted update server: " + source["server_url"])
        else:
            self.update_server_url.set_text(read_console_url() or "")

    def _update_source_changed(self, *_args):
        self.update_source_consent.set_active(False)
        self.update_available = False
        self.update_manifest = None
        self.install_update_button.set_visible(False)
        self._sync_update_buttons()

    def _sync_update_buttons(self):
        if not hasattr(self, "check_update_button"):
            return
        ready = not self.busy and not self.update_busy
        self.check_update_button.set_sensitive(ready)
        self.trust_update_button.set_sensitive(bool(
            ready and self.update_source_consent.get_active()
            and self.update_server_url.get_text().strip()
            and self.update_server_pin.get_text().strip()))
        self.install_update_button.set_sensitive(bool(ready and self.update_available))

    def _trust_update_source(self, *_args):
        if self.busy or self.update_busy or not self.update_source_consent.get_active():
            return
        data = {"server_url": self.update_server_url.get_text(),
                "tls_fingerprint": self.update_server_pin.get_text()}
        self.update_busy = True
        self._sync_buttons()
        self.update_status.set_text("Checking the server certificate and requesting local administrator approval…")

        def worker():
            try:
                outcome = subprocess.run([PKEXEC, UPDATE_HELPER, "--trust"],
                    input=json.dumps(data), stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, timeout=90, check=False)
                if outcome.returncode in (126, 127):
                    message = "Administrator approval was cancelled. The update server was not saved."
                elif outcome.returncode != 0:
                    message = "Server trust was refused. Check the address and fingerprint in the Nexus console."
                else:
                    result = json.loads(outcome.stdout)
                    message = ("Nexus update server trusted." if result.get("status") == "source_trusted"
                               else "Unexpected trust result. Check the update source.")
            except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
                message = "Could not trust the update server. Check its private network connection."
            GLib.idle_add(self._finish_update_source, message)

        Thread(target=worker, daemon=True).start()

    def _finish_update_source(self, message: str):
        self.update_busy = False
        self.update_source_consent.set_active(False)
        self._load_update_source()
        self.update_status.set_text(message)
        self._sync_buttons()
        if message == "Nexus update server trusted.":
            self._check_server_update()
        return False

    def _check_server_update(self, *_args):
        if self.busy or self.update_busy:
            return
        try:
            source = read_update_source()
        except ClientUpdateError as exc:
            self.update_status.set_text(str(exc))
            return
        if source is None:
            self.update_status.set_text(
                "No server is trusted. Copy the HTTPS address and fingerprint from the Nexus console above, then approve it here.")
            return
        current = client_version()
        self.update_busy = True
        self.update_available = False
        self.install_update_button.set_visible(False)
        self.update_status.set_text("Checking the trusted Nexus server…")
        self._sync_buttons()

        def worker():
            try:
                result = check_for_update(source, current)
                error = None
            except ClientUpdateError as exc:
                result = None
                error = str(exc)
            GLib.idle_add(self._finish_update_check, result, error)

        Thread(target=worker, daemon=True).start()

    def _finish_update_check(self, result, error):
        self.update_busy = False
        if error:
            self.update_available = False
            self.update_manifest = None
            self.update_status.set_text(error)
        elif result and result["update_available"]:
            self.update_available = True
            self.update_manifest = result
            self.update_status.set_text(
                f"Version {result['latest_version']} is available (installed: {result['current_version']}).")
            self.install_update_button.set_visible(True)
        elif result:
            self.update_available = False
            self.update_manifest = result
            self.update_status.set_text(
                f"This client is up to date ({result['current_version']}).")
            self.install_update_button.set_visible(False)
        self._sync_buttons()
        return False

    def _install_server_update(self, *_args):
        if self.busy or self.update_busy or not self.update_available:
            return
        self.update_busy = True
        self._sync_buttons()
        self.update_status.set_text("Requesting administrator approval; the helper will download and verify the update…")

        def worker():
            try:
                outcome = subprocess.run([PKEXEC, UPDATE_HELPER, "--install"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, timeout=360, check=False)
                if outcome.returncode in (126, 127):
                    message = "Administrator approval was cancelled. No update was installed."
                elif outcome.returncode != 0:
                    message = "The update was refused or could not be installed. Check package status and retry."
                else:
                    result = json.loads(outcome.stdout)
                    if result.get("status") == "updated":
                        message = (f"Updated to {result.get('installed_version')}. Close and reopen Nexus Linux Client "
                                   "to use the new version.")
                    elif result.get("status") == "up_to_date":
                        message = f"No update is available. This client is already at {result.get('installed_version')}."
                    else:
                        message = "Unexpected update result. Check package status before retrying."
            except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
                message = "Update result is unknown. Refresh the client version before retrying."
            GLib.idle_add(self._finish_client_update, message)

        Thread(target=worker, daemon=True).start()

    def _finish_client_update(self, message: str):
        self.update_busy = False
        self.update_available = False
        self.install_update_button.set_visible(False)
        self.update_status.set_text(message)
        self.version_label.set_text("LINUX CLIENT " + client_version() + "  ·  LOCAL UI")
        self._sync_buttons()
        return False

    def _pair_changed(self, *_args):
        self.pair_consent.set_active(False)
        self._sync_pair_buttons()

    def _sync_pair_buttons(self, *_args):
        self.pair_button.set_sensitive(bool(
            self.installed and not self.busy and self.pair_eligible
            and not self.pair_attempted and self.pair_consent.get_active()
            and self.pair_host.get_text().strip() and self.pair_name.get_text().strip()
            and self.pair_port.get_text().strip() and self.pair_key.get_text()))

    def _enrollment_code_changed(self, *_args):
        self.enrollment_attempted = False
        self.enroll_consent.set_active(False)
        try:
            details = parse_setup_code(self.enroll_code.get_text())
        except PairError:
            self.enrollment_details = None
            self.enroll_code_preview.set_text("Paste a valid setup code from the Nexus console.")
        else:
            self.enrollment_details = details
            self.enroll_code_preview.set_text(
                f"Nexus: {details['nexus_url']} · UrBackup: {details['urbackup_server']}:{details['urbackup_port']} · "
                f"Client: {details['client_name']} · expires {time.strftime('%H:%M', time.localtime(details['expires_epoch']))}")
        self._sync_enrollment_button()

    def _sync_enrollment_button(self, *_args):
        if hasattr(self, "enroll_button"):
            self.enroll_button.set_sensitive(bool(
                self.installed and not self.busy and not self.enrollment_attempted
                and self.enrollment_details and self.enroll_consent.get_active()))

    def enroll_server(self, *_args):
        if (not self.installed or self.busy or self.enrollment_attempted
                or not self.enroll_consent.get_active() or not self.enrollment_details):
            return
        code = self.enroll_code.get_text()
        try:
            parse_setup_code(code)
        except PairError as exc:
            self.enroll_result.set_text(str(exc))
            return
        self.enroll_code.set_text("")
        self.enrollment_details = None
        self.enroll_consent.set_active(False)
        self.enrollment_attempted = True
        self.busy = True
        self._sync_buttons()
        self.enroll_result.set_text("Requesting local administrator approval and connecting securely…")

        def worker():
            try:
                outcome = subprocess.run([PKEXEC, PAIR_HELPER, "--enroll"],
                    input=json.dumps({"setup_code": code}), stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, timeout=120, check=False)
                if outcome.returncode in (126, 127):
                    message = "Administrator approval was cancelled or unavailable. Create a fresh code before trying again."
                elif outcome.returncode != 0:
                    message = "Setup was refused or its outcome is unknown. Refresh UrBackup status before retrying."
                else:
                    result = json.loads(outcome.stdout)
                    if result.get("status") == "connection_reported" and result.get("connection_reported") is True:
                        message = "UrBackup reports this computer connected. No backup or restore has been verified."
                        if result.get("update_source_saved") is False:
                            message += " Configure a trusted update server in Companion."
                    elif result.get("status") == "settings_submitted_unverified":
                        message = "Setup was submitted; connection is not yet verified. Click Refresh after UrBackup reconnects."
                        if result.get("update_source_saved") is False:
                            message += " Configure a trusted update server in Companion."
                    else:
                        message = "Unexpected setup result. Inspect UrBackup status before continuing."
            except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
                message = "Setup outcome unknown. Refresh UrBackup status and create a fresh code if needed."
            GLib.idle_add(self._finish_enrollment, message)

        Thread(target=worker, daemon=True).start()

    def _finish_enrollment(self, message: str):
        self.busy = False
        self.enroll_result.set_text(message)
        self._load_update_source()
        self._sync_buttons()
        self.refresh()
        return False

    def pair_server(self, *_args):
        if not self.installed or self.busy or not self.pair_consent.get_active():
            return
        try:
            data = {
                "server": self.pair_host.get_text(),
                "port": int(self.pair_port.get_text()),
                "client_name": self.pair_name.get_text(),
                "auth_key": self.pair_key.get_text(),
            }
            validate_pair_request(data)
        except (PairError, ValueError) as exc:
            self.pair_result.set_text(str(exc) if isinstance(exc, PairError)
                                      else "Enter a valid UrBackup port number.")
            return
        self.pair_key.set_text("")
        self.pair_consent.set_active(False)
        self.pair_attempted = True  # No same-session replays after unknown outcome.
        self.busy = True
        self._sync_buttons()
        self.pair_result.set_text("Awaiting local approval; checking UrBackup client settings…")

        def worker():
            try:
                outcome = subprocess.run([PKEXEC, PAIR_HELPER, "--pair"],
                    input=json.dumps(data), stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, timeout=120, check=False)
                if outcome.returncode in (126, 127):
                    message = "Administrator approval cancelled or unavailable. No pairing confirmed."
                elif outcome.returncode != 0:
                    message = "Pairing refused or outcome unknown. Inspect client status before retrying."
                else:
                    result = json.loads(outcome.stdout)
                    if result.get("status") == "connection_reported" and result.get("connection_reported") is True:
                        message = "UrBackup reports a connection to the selected server. No backup or restore verified."
                    elif result.get("status") == "settings_submitted_unverified":
                        message = "UrBackup settings submitted; connection not yet verified. Click Refresh after the client reconnects."
                    else:
                        message = "Unexpected pairing result. Inspect UrBackup before retrying."
            except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
                message = "Pairing outcome unknown. Inspect UrBackup status before retrying."
            GLib.idle_add(self._finish_pair, message)

        Thread(target=worker, daemon=True).start()

    def _finish_pair(self, message: str):
        self.busy = False
        self.pair_result.set_text(message)
        self._sync_buttons()
        self.refresh()
        return False

    def refresh(self, *_args):
        if self.busy:
            return
        self.busy = True
        self.client_status.set_text("Checking local UrBackup client…")
        self.connection_badge.set_text("Refreshing connection status…")
        for css_class in ("nexus-reported", "nexus-warning", "nexus-unknown"):
            self.connection_badge.remove_css_class(css_class)
        self.connection_badge.add_css_class("nexus-unknown")
        self._sync_buttons()

        def worker():
            try:
                snapshot = probe()
                probe_failed = False
            except Exception:
                # Unknown is different from "not installed".
                snapshot = ClientSnapshot(False, False, None, False, False, ())
                probe_failed = True
            GLib.idle_add(self._finish_refresh, snapshot, probe_failed)

        Thread(target=worker, daemon=True).start()

    def _finish_refresh(self, snapshot: ClientSnapshot, probe_failed: bool = False):
        self.busy = False
        self.installed = snapshot.installed
        self.last_snapshot = snapshot
        self.last_observed_at = time.time()
        self.pair_eligible = bool(
            snapshot.backend_readable and snapshot.connected_reported is False
            and snapshot.reported_servers == 0
            and snapshot.internet_status in ("no_server", "wait_local"))
        self.client_status.set_text(
            "UrBackup status check unavailable" if probe_failed
            else "UrBackup client found" if snapshot.installed
            else "UrBackup client not installed or not trusted")
        if snapshot.backend_readable:
            if snapshot.connected_reported and snapshot.reported_servers == 0:
                message = "UrBackup reports Internet connectivity but an empty server list. Verify the client is online in the server console; backups are not confirmed."
            elif snapshot.reported_servers == 0 and snapshot.internet_status == "connecting_failed":
                message = "UrBackup Internet mode failed to connect. For a new VPN client, create a fresh one-time code in the Nexus console and check the server address, TCP port and firewall. Existing configuration is not overwritten here."
            elif snapshot.reported_servers == 0 and snapshot.internet_status in ("no_server", "wait_local"):
                message = "No server reported yet. On the same subnet, UrBackup should discover this computer without a key. For a VPN or another subnet, create a one-time setup code in the Nexus console. Check the server service, wait about a minute and Refresh."
            elif snapshot.reported_servers == 0:
                message = f"No servers listed, connection state {snapshot.internet_status or 'unknown'}. Wait for client startup or inspect its settings before pairing."
            elif snapshot.connected_reported and snapshot.internet_status == "connected":
                message = f"UrBackup reports an Internet connection ({snapshot.reported_servers} server(s)). This does not verify a backup or server identity independently."
            else:
                message = f"UrBackup reports {snapshot.reported_servers} server(s), connection state {snapshot.internet_status or 'unknown'}. Backups are unverified."
        else:
            message = "Could not read UrBackup status. Check the local service, then refresh."
        if probe_failed:
            message = "Local client probe failed. Check the UrBackup service, then Refresh."
        self.server_status.set_text(message)
        presentation = connection_presentation(snapshot)
        self.connection_badge.set_text(
            "Connection status unknown" if probe_failed else presentation.text)
        for css_class in ("nexus-reported", "nexus-warning", "nexus-unknown"):
            self.connection_badge.remove_css_class(css_class)
        self.connection_badge.add_css_class(
            "nexus-unknown" if probe_failed else "nexus-" + presentation.style)
        child = self.folder_rows.get_first_child()
        while child:
            following = child.get_next_sibling()
            self.folder_rows.remove(child)
            child = following
        if snapshot.folder_list_readable:
            entries = snapshot.folders or ("No configured folders reported",)
            for folder in entries:
                self.folder_rows.append(label("• " + folder, selectable=True))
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
        display = Gdk.Display.get_default()
        if display is not None and not getattr(self, "_glass_css_loaded", False):
            css_path = Path(GLASS_CSS)
            if not css_path.is_file():
                css_path = Path(__file__).with_name("classic-glass.css")
            if css_path.is_file():
                provider = Gtk.CssProvider()
                provider.load_from_path(str(css_path))
                Gtk.StyleContext.add_provider_for_display(
                    display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
                self._glass_css_loaded = True
        window = self.props.active_window
        if window is None:
            window = ClientWindow(self)
        window.present()


def main() -> int:
    return ClientApplication().run([])


if __name__ == "__main__":
    raise SystemExit(main())
