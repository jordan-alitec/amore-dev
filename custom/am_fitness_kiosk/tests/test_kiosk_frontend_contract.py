from pathlib import Path

from odoo.tests.common import TransactionCase, tagged


MODULE_ROOT = Path(__file__).resolve().parents[1]


@tagged("post_install", "-at_install")
class TestKioskFrontendContract(TransactionCase):
    def _read(self, relative_path):
        return (MODULE_ROOT / relative_path).read_text(encoding="utf-8")

    def test_only_active_scanner_is_loaded_and_legacy_assets_remain_inactive(self):
        manifest = self._read("__manifest__.py")

        self.assertIn("static/src/js/fitness_main_menu.js", manifest)
        for inactive_asset in (
            "static/src/js/fitness_kiosk_mode.js",
            "static/src/js/qr_camera_scanner.js",
            "static/src/js/qr_scanner_utils.js",
            "static/src/xml/kiosk_mode.xml",
        ):
            self.assertNotIn(inactive_asset, manifest)
        self.assertIn(
            "DEPRECATED",
            self._read("static/src/xml/kiosk_mode.xml"),
            "The legacy scanner template must retain its inactive warning.",
        )

    def test_active_public_kiosk_has_no_monitor_poll_or_auto_resume_path(self):
        active_source = "\n".join(
            self._read(path)
            for path in (
                "static/src/js/fitness_main_menu.js",
                "static/src/js/fitness_checkin_results.js",
                "static/src/js/public_kiosk_bootstrap.js",
            )
        ).lower()

        for forbidden in (
            "monitor_get_queue",
            "monitor_sync",
            "monitor_get_detail",
            "action_allow_gym",
            "bus_service",
            "waiting_rescan poll",
            "auto_resume",
        ):
            self.assertNotIn(forbidden, active_source)

    def test_safe_result_template_does_not_mix_legacy_member_content(self):
        template = self._read("static/src/xml/fitness_checkin_results.xml")

        self.assertIn('t-if="widget.isSafeResult"', template)
        self.assertIn('t-if="!widget.isSafeResult"', template)
        self.assertIn('t-esc="widget.results.message"', template)
        self.assertIn("o_countdown_timer", template)

    def test_numeric_partner_process_adapter_is_removed(self):
        source = self._read("models/member_checkin.py")

        self.assertNotIn("def process_member_checkin(", source)
        self.assertNotIn("'record_id': checkin.id", source)
