# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestApiKeyAndLog(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.create_test_user("am_unit_test_api")

    def test_generate_and_validate_api_key(self):
        key_model = self.env["api.key"]
        result = key_model.generate_api_key(
            self.user.id,
            "Test Key",
            expiry_days=1,
            rate_limit_tier="basic",
        )

        self.assertTrue(result["raw_key"])
        self.assertTrue(result["key_preview"])
        self.assertEqual(len(result["key_preview"]), 11)

        user, message = key_model.validate_api_key(result["raw_key"])
        self.assertEqual(user, self.user)
        self.assertEqual(message, "Valid")

        api_key = key_model.browse(result["api_key_id"])
        self.assertEqual(api_key.usage_count, 1)
        self.assertTrue(api_key.last_used)

    def test_revoke_api_key_blocks_validation(self):
        key_model = self.env["api.key"]
        result = key_model.generate_api_key(self.user.id, "Revoked Key")
        api_key = key_model.browse(result["api_key_id"])

        api_key.action_revoke()

        user, message = key_model.validate_api_key(result["raw_key"])
        self.assertFalse(user)
        self.assertEqual(message, "Invalid API key")
        self.assertFalse(api_key.is_active)

    def test_regenerate_api_key_refreshes_hash_and_returns_wizard_action(self):
        key_model = self.env["api.key"]
        result = key_model.generate_api_key(self.user.id, "Rotate Key")
        api_key = key_model.browse(result["api_key_id"])
        old_hash = api_key.key_hash

        action = api_key.action_regenerate()
        api_key.invalidate_recordset(["key_hash"])

        self.assertEqual(action["res_model"], "api.key.wizard")
        self.assertEqual(action["target"], "new")
        self.assertNotEqual(api_key.key_hash, old_hash)

    def test_validate_api_key_rejects_expired_key(self):
        key_model = self.env["api.key"]
        result = key_model.generate_api_key(self.user.id, "Expired Key", expiry_days=1)
        api_key = key_model.browse(result["api_key_id"])
        api_key.write({"expiry_date": fields.Datetime.now() - timedelta(days=1)})

        user, message = key_model.validate_api_key(result["raw_key"])
        self.assertFalse(user)
        self.assertEqual(message, "API key expired")

    def test_validate_api_key_rejects_ip_not_whitelisted(self):
        key_model = self.env["api.key"]
        result = key_model.generate_api_key(self.user.id, "IP Restricted Key")
        api_key = key_model.browse(result["api_key_id"])
        api_key.write({"ip_whitelist": "127.0.0.1,10.0.0.1"})

        user, message = key_model.validate_api_key(result["raw_key"], request_ip="192.168.1.1")
        self.assertFalse(user)
        self.assertEqual(message, "IP address not allowed")

    def test_log_request_sanitizes_sensitive_values(self):
        key_model = self.env["api.key"]
        log_model = self.env["api.request.log"]
        result = key_model.generate_api_key(self.user.id, "Log Key")

        log = log_model.log_request(
            result["api_key_id"],
            "/api/test",
            "POST",
            200,
            request_data={
                "username": "member",
                "password": "secret",
                "token": "abc123",
                "nric": "S1234567A",
            },
        )

        self.assertEqual(log.endpoint, "/api/test")
        self.assertIn("***REDACTED***", log.request_data)
        self.assertIn('"username": "member"', log.request_data)

    def test_usage_stats_counts_recent_logs(self):
        key_model = self.env["api.key"]
        log_model = self.env["api.request.log"]
        result = key_model.generate_api_key(self.user.id, "Stats Key")

        log_model.log_request(result["api_key_id"], "/api/one", "GET", 200, response_time_ms=10, success=True)
        log_model.log_request(result["api_key_id"], "/api/one", "GET", 500, response_time_ms=30, success=False)
        stats = log_model.get_api_usage_stats(api_key_id=result["api_key_id"], days=1)

        self.assertEqual(stats["total_requests"], 2)
        self.assertEqual(stats["successful_requests"], 1)
        self.assertEqual(stats["failed_requests"], 1)
        self.assertAlmostEqual(stats["avg_response_time"], 20.0)
        self.assertEqual(stats["endpoints"]["/api/one"]["count"], 2)

    def test_cleanup_old_logs_removes_stale_entries(self):
        key_model = self.env["api.key"]
        log_model = self.env["api.request.log"]
        result = key_model.generate_api_key(self.user.id, "Cleanup Key")

        old_log = log_model.log_request(result["api_key_id"], "/api/old", "GET", 200)
        recent_log = log_model.log_request(result["api_key_id"], "/api/recent", "GET", 200)
        old_log.write({"request_time": fields.Datetime.now() - timedelta(days=120)})
        recent_log.write({"request_time": fields.Datetime.now()})

        removed = log_model.cleanup_old_logs(days=90)

        self.assertEqual(removed, 1)
        self.assertFalse(old_log.exists())
        self.assertTrue(recent_log.exists())
