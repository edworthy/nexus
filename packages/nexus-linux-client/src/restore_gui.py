"""GTK4 local copy-only recovery panel, no root and no network calls."""
from __future__ import annotations

from threading import Thread
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

from safe_restore import SafeRestoreError, copy_downloaded_file


class SafeRestorePanel(Gtk.Box):
    """Single downloaded file into a separate, already existing home subfolder."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.source: str | None = None
        self.destination: str | None = None
        self.busy = False

        heading = Gtk.Label(label="Safe file recovery", xalign=0)
        heading.add_css_class("title-3")
        self.append(heading)
        intro = Gtk.Label(
            label="First browse backup versions in the authenticated UrBackup web interface and download ONE file. Nexus copies the downloaded file into a different folder without overwriting anything. ZIP extraction, system paths and original-file replacement are not supported.",
            xalign=0)
        intro.set_wrap(True)
        self.append(intro)

        self.choose_source = Gtk.Button(label="Choose downloaded recovery file…")
        self.choose_source.set_halign(Gtk.Align.START)
        self.choose_source.connect("clicked", self._open_source)
        self.append(self.choose_source)
        self.source_label = Gtk.Label(label="No downloaded file selected", xalign=0)
        self.source_label.set_wrap(True)
        self.source_label.add_css_class("dim-label")
        self.append(self.source_label)

        self.choose_dest = Gtk.Button(label="Choose separate destination folder…")
        self.choose_dest.set_halign(Gtk.Align.START)
        self.choose_dest.connect("clicked", self._open_destination)
        self.append(self.choose_dest)
        self.destination_label = Gtk.Label(label="No destination folder selected", xalign=0)
        self.destination_label.set_wrap(True)
        self.destination_label.add_css_class("dim-label")
        self.append(self.destination_label)

        self.approval = Gtk.CheckButton(
            label="I selected the intended downloaded file and a different destination folder. Create a NEW file only; never overwrite existing files.")
        self.approval.connect("toggled", self._update_buttons)
        self.append(self.approval)
        self.copy_button = Gtk.Button(label="Copy recovered file (no overwrite)")
        self.copy_button.add_css_class("suggested-action")
        self.copy_button.set_halign(Gtk.Align.START)
        self.copy_button.connect("clicked", self._copy)
        self.append(self.copy_button)
        self.result = Gtk.Label(
            label="A local file copy is NOT proof that the file came from the selected UrBackup backup version. Compare its SHA-256 against trusted evidence.",
            xalign=0)
        self.result.set_wrap(True)
        self.result.set_selectable(True)
        self.append(self.result)
        self._update_buttons()

    def _update_buttons(self, *_args):
        self.copy_button.set_sensitive(bool(self.source and self.destination and
                                            self.approval.get_active() and not self.busy))
        self.choose_source.set_sensitive(not self.busy)
        self.choose_dest.set_sensitive(not self.busy)
        self.approval.set_sensitive(bool(self.source and self.destination and not self.busy))

    def _open_source(self, *_args):
        dialog = Gtk.FileDialog(title="Choose one file downloaded from UrBackup")
        dialog.open(self.get_root(), None, self._source_selected)

    def _source_selected(self, dialog: Gtk.FileDialog, response):
        try:
            chosen = dialog.open_finish(response)
            name = chosen.get_path()
            if name is None:
                raise SafeRestoreError("Select a local downloaded file.")
        except GLib.Error:
            return
        except SafeRestoreError as exc:
            self.result.set_text(str(exc))
            return
        self.source = name
        self.source_label.set_text(name)
        self.approval.set_active(False)
        self._update_buttons()

    def _open_destination(self, *_args):
        dialog = Gtk.FileDialog(title="Choose a DIFFERENT home subfolder")
        dialog.select_folder(self.get_root(), None, self._destination_selected)

    def _destination_selected(self, dialog: Gtk.FileDialog, response):
        try:
            chosen = dialog.select_folder_finish(response)
            name = chosen.get_path()
            if name is None:
                raise SafeRestoreError("Choose a local home subfolder.")
        except GLib.Error:
            return
        except SafeRestoreError as exc:
            self.result.set_text(str(exc))
            return
        self.destination = name
        self.destination_label.set_text(name)
        self.approval.set_active(False)
        self._update_buttons()

    def _copy(self, *_args):
        if not self.source or not self.destination or not self.approval.get_active() or self.busy:
            return
        src, dst = self.source, self.destination
        self.busy = True
        self._update_buttons()
        self.result.set_text("Copying into a new file. The downloaded original is unchanged…")

        def worker():
            try:
                reply = copy_downloaded_file(src, dst)
                message = ("Recovery copy created: " + reply["destination"] +
                           "\nBytes copied: " + str(reply["bytes_copied"]) +
                           "\nLocal SHA-256: " + reply["sha256"] +
                           "\nUrBackup version/origin and restore integrity are NOT independently verified.")
            except (SafeRestoreError, OSError) as exc:
                message = str(exc) if isinstance(exc, SafeRestoreError) else (
                    "The recovery file could not be copied safely; existing files were not overwritten.")
            GLib.idle_add(self._finished, message)

        Thread(target=worker, daemon=True).start()

    def _finished(self, message: str):
        self.busy = False
        self.approval.set_active(False)
        self.result.set_text(message)
        self._update_buttons()
        return False
