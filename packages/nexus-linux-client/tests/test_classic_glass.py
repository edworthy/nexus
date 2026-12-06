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
