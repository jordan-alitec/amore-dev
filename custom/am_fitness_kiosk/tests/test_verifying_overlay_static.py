from pathlib import Path
import unittest


MODULE_ROOT = Path(__file__).resolve().parents[1]


def read_module_file(relative_path):
    return (MODULE_ROOT / relative_path).read_text(encoding="utf-8")


class TestVerifyingOverlayStatic(unittest.TestCase):
    def test_verifying_overlay_assets_are_wired(self):
        template = read_module_file("static/src/xml/fitness_main_menu.xml")
        styles = read_module_file("static/src/scss/kiosk_mode.scss")
        script = read_module_file("static/src/js/fitness_main_menu.js")

        self.assertIn("o_amore_verifying_overlay", template)
        self.assertIn("VERIFYING", template)
        self.assertIn("@keyframes amore-verifying-bars", styles)
        self.assertIn(".o_amore_verifying_bar", styles)
        self.assertIn("_showVerifyingOverlay", script)
        self.assertIn("_hideVerifyingOverlay", script)

    def test_main_menu_has_background_with_company_and_datetime_overlays(self):
        template = read_module_file("static/src/xml/fitness_main_menu.xml")
        styles = read_module_file("static/src/scss/kiosk_mode.scss")
        script = read_module_file("static/src/js/fitness_main_menu.js")

        self.assertIn("o_amore_main_menu_background", template)
        self.assertIn("o_amore_main_menu_datetime", template)
        self.assertIn("o_amore_main_menu_hero", template)
        self.assertNotIn("o_amore_main_menu_instruction_card", template)
        self.assertIn("kiosk-main-menu-reference.png", styles)
        self.assertIn('"ITC Avant Garde Gothic"', styles)
        self.assertIn('"Avenir"', styles)
        self.assertIn("--amore-lime: #d7df23;", styles)
        self.assertIn("o_amore_main_menu_time_box", styles)
        self.assertIn("o_amore_main_menu_branch", styles)
        self.assertIn("background-size: contain;", styles)
        self.assertIn("hours + '.' + minutes + meridiem", script)


if __name__ == "__main__":
    unittest.main()
