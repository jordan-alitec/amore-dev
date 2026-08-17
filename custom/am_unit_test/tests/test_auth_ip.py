# -*- coding: utf-8 -*-

from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests.common import tagged

from .common import AmUnitTestCase


class _DummyCursor:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


@tagged("post_install", "-at_install", "am_unit_test")
class TestAuthIp(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.create_test_user("am_unit_test_ip")
        cls.mapping = cls.env["auth.ip.mapping"].create(
            {
                "name": "Test IP",
                "ip_address": "10.0.0.1",
                "user_id": cls.user.id,
                "active": True,
            }
        )

    def test_login_returns_mapped_user_for_matching_ip(self):
        from odoo.addons.am_auth_ip.models import res_users as auth_users_module

        fake_request = SimpleNamespace(
            httprequest=SimpleNamespace(environ={"REMOTE_ADDR": "10.0.0.1"})
        )
        fake_registry = SimpleNamespace(cursor=lambda: _DummyCursor())
        with patch.object(auth_users_module, "request", fake_request), patch.object(
            auth_users_module.api, "Environment", return_value=self.env
        ), patch.object(auth_users_module, "registry", return_value=fake_registry):
            uid = auth_users_module.ResUsers._login(self.env.cr.dbname, "ignored", "ignored", {})

        self.assertEqual(uid, self.user.id)
