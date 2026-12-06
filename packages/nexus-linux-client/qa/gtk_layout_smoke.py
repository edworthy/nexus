#!/usr/bin/env python3
"""Optional real GTK4 geometry smoke test, to run in a desktop session.

Unlike source-only tests, this opens an unprivileged window and inspects its
actual allocated widget sizes. It never contacts UrBackup or executes helpers.

Run on a Debian/Ubuntu GUI with Gtk4/gi installed:
    /usr/bin/python3 packages/nexus-linux-client/qa/gtk_layout_smoke.py
Or under a test X server:
    xvfb-run -a /usr/bin/python3 packages/nexus-linux-client/qa/gtk_layout_smoke.py
"""
from __future__ import annotations

from pathlib import Path
import sys
import time
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))


def pump(context, duration: float = 0.45) -> None:
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        while context.pending():
            context.iteration(False)
        time.sleep(0.02)


def main() -> int:
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gio, GLib, Gtk
    except (ImportError, ValueError) as exc:
        print("FAIL: install python3-gi and gir1.2-gtk-4.0:", exc, file=sys.stderr)
        return 2

    try:
        Gtk.init()
    except Exception as exc:
        print("FAIL: no usable desktop display (try xvfb-run):", exc, file=sys.stderr)
        return 2

    import client_gui

    app = Gtk.Application(
        application_id="org.nexus.LinuxClient.LayoutSmoke",
        flags=Gio.ApplicationFlags.NON_UNIQUE,
    )
    if not app.register(None):
        print("FAIL: could not register GTK4 smoke application", file=sys.stderr)
        return 2

    # Never probe a live UrBackup service or write a configuration setting.
    with patch.object(client_gui.ClientWindow, "refresh", lambda self, *_: None):
        with patch.object(client_gui, "read_console_url", lambda: None):
            with patch.object(client_gui, "autostart_enabled", lambda: False):
                window = client_gui.ClientWindow(app)
    try:
        window.set_default_size(860, 740)
        window.present()
        context = GLib.MainContext.default()
        pump(context)

        viewport_height = window.scroller.get_allocated_height()
        window_height = window.get_allocated_height()
        if viewport_height < 280 or window_height < 480:
            raise AssertionError(
                "Scroll viewport collapsed: viewport={}px, window={}px"
                .format(viewport_height, window_height)
            )
        if viewport_height < window_height * 0.55:
            raise AssertionError(
                "Most of the window is blank: viewport={}px, window={}px"
                .format(viewport_height, window_height)
            )
        if window.client_status.get_allocated_height() <= 0:
            raise AssertionError("Connection status tile did not receive space")

        for page in ("connect", "folders", "companion"):
            window.sections.set_visible_child_name(page)
            pump(context, 0.15)
            if window.sections.get_visible_child_name() != page:
                raise AssertionError("Cannot select page: " + page)
            if window.sections.get_allocated_height() <= 0:
                raise AssertionError("Page has zero allocated height: " + page)

        print("PASS: GTK4 layout allocated a visible scroll viewport and all 3 pages")
        print("window={}px, scroll viewport={}px".format(
            window_height, viewport_height))
        return 0
    except AssertionError as exc:
        print("FAIL: " + str(exc), file=sys.stderr)
        return 1
    finally:
        window.close()


if __name__ == "__main__":
    raise SystemExit(main())
