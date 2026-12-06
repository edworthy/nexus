"""Headless regression gates for the GTK4 Classic Glass Linux Client."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
GUI = SRC / "client_gui.py"
CSS = SRC / "classic-glass.css"
BUILDER = ROOT / "build-deb.sh"
AUDIT = ROOT / "qa/verify_client.py"


class ClassicGlassTests(unittest.TestCase):
    def test_gui_stays_valid_python_without_importing_gtk(self):
        ast.parse(GUI.read_text(encoding="utf-8"), filename=str(GUI))

    def test_native_cards_preserve_local_approval_controls(self):
        source = GUI.read_text(encoding="utf-8")
        for required in (
            "root.append(hero)", "nexus-banner", "nexus-root",
            "glass_card(content", "pair_card.append(self.pair_host)",
            "folders_card.append(self.choose_button)",
            "folders_card.append(self.approval)",
            "inventory_card.append(self.folder_rows)",
            "companion_card.append(self.tray_launch)",
            "self._sync_buttons()", "self.pair_consent",
            "GLASS_CSS", "Gtk.CssProvider", "Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION",
        ):
            with self.subTest(required=required):
                self.assertIn(required, source)

    def test_guided_pages_and_installed_version_are_exposed(self):
        source = GUI.read_text(encoding="utf-8")
        for required in (
            "Gtk.StackSwitcher()", "Gtk.Stack()", "set_vhomogeneous(False)",
            '"connect", "1 · Connect"', '"folders", "2 · Folders"',
            '"companion", "3 · Companion"',
            "glass_card(connect_page)", "glass_card(folders_page)",
            "glass_card(companion_page)", "self.connection_badge",
            'Path(__file__).with_name("classic-glass.css")',
            "CLIENT_VERSION", "client_version()", "probe_failed",
        ):
            with self.subTest(required=required):
                self.assertIn(required, source)

    def test_version_marker_is_built_and_audited(self):
        builder = BUILDER.read_text(encoding="utf-8")
        verifier = AUDIT.read_text(encoding="utf-8")
        for required in ("client_presentation.py", "/VERSION", "classic-glass.css"):
            with self.subTest(required=required):
                self.assertIn(required, builder)
                self.assertIn(required, verifier)

    def test_scrolled_viewport_must_fill_the_window(self):
        # Previous GTK4 client showed only "Backup setup" and a blank
        # window: the ScrolledWindow had its default vexpand=False.
        source = GUI.read_text(encoding="utf-8")
        self.assertIn("scroller.set_vexpand(True)", source)
        self.assertIn("scroller.set_hexpand(True)", source)
        self.assertIn("root.append(scroller)", source)
        self.assertIn("self.scroller = scroller", source)
        self.assertIn("content.set_hexpand(True)", source)
        self.assertIn("content.set_halign(Gtk.Align.FILL)", source)
        # The real GUI smoke test checks allocated height, not only symbols.
        smoke = ROOT / "qa/gtk_layout_smoke.py"
        self.assertTrue(smoke.is_file())
        smoke_source = smoke.read_text(encoding="utf-8")
        ast.parse(smoke_source, filename=str(smoke))
        self.assertIn("window.scroller.get_allocated_height()", smoke_source)
        self.assertIn("window.sections.set_visible_child_name(page)", smoke_source)
        self.assertIn("patch.object(client_gui.ClientWindow, \"refresh\"", smoke_source)

    def test_headings_are_not_text_selection_surfaces(self):
        source = GUI.read_text(encoding="utf-8")
        self.assertIn("selectable: bool = False", source)
        self.assertIn("item.set_selectable(selectable)", source)
        self.assertIn('label("• " + folder, selectable=True)', source)

    def test_glass_css_is_bundled_and_audited(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn(".nexus-banner", css)
        self.assertIn(".nexus-card", css)
        self.assertIn(".nexus-status-card", css)
        self.assertIn(".nexus-client button.suggested-action", css)
        self.assertIn("classic-glass.css", BUILDER.read_text(encoding="utf-8"))
        self.assertIn("classic-glass.css", AUDIT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
