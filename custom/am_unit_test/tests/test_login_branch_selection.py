# -*- coding: utf-8 -*-

from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests.common import tagged

from .common import AmUnitTestCase


class _FakeSession(dict):
    def __init__(self):
        super().__init__()
        self.context = {}
        self.uid = None


class _FakeResponse:
    def __init__(self):
        self.cookies = {}

    def set_cookie(self, key, value, **kwargs):
        self.cookies[key] = (value, kwargs)


@tagged("post_install", "-at_install", "am_unit_test")
class TestLoginBranchSelection(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.other_company = cls.env["res.company"].create({"name": "Am Unit Test Login B"})
        cls.user = cls.create_test_user("am_unit_test_login")
        cls.user.write({"company_ids": [(6, 0, [cls.env.company.id, cls.other_company.id])]})

    def test_parse_company_id_accepts_list_and_invalid_input(self):
        from odoo.addons.am_login_branch_selection.controllers.main import Website

        controller = Website()
        self.assertEqual(controller._am_login_parse_company_id([str(self.other_company.id)]), self.other_company.id)
        self.assertIsNone(controller._am_login_parse_company_id("abc"))

    def test_apply_branch_selects_requested_company_when_allowed(self):
        from odoo.addons.am_login_branch_selection.controllers.main import Website
        from odoo.addons.am_login_branch_selection.models.ir_http import AM_LOGIN_BRANCH_SESSION_KEY
        import odoo.addons.am_login_branch_selection.controllers.main as controller_module

        fake_request = SimpleNamespace(
            env=SimpleNamespace(user=self.env.user),
            session=_FakeSession(),
            update_env=lambda **kwargs: None,
        )

        def _update_env(user=None, **kwargs):
            fake_request.env = SimpleNamespace(user=self.env["res.users"].browse(user))

        fake_request.update_env = _update_env
        controller = Website()
        with patch.object(controller_module, "request", fake_request):
            controller._am_login_apply_branch(self.user.id, self.other_company.id)

        self.assertEqual(fake_request.session[AM_LOGIN_BRANCH_SESSION_KEY], self.other_company.id)
        self.assertEqual(fake_request.session.context["allowed_company_ids"][0], self.other_company.id)

    def test_set_cids_cookie_uses_allowed_company_order(self):
        from odoo.addons.am_login_branch_selection.controllers.main import Website
        import odoo.addons.am_login_branch_selection.controllers.main as controller_module

        fake_request = SimpleNamespace(
            env=SimpleNamespace(user=self.env["res.users"].browse(self.user.id)),
            session=_FakeSession(),
        )
        fake_request.session.context = {
            "allowed_company_ids": [self.other_company.id, self.env.company.id],
        }
        response = _FakeResponse()
        controller = Website()
        with patch.object(controller_module, "request", fake_request):
            controller._am_login_set_cids_cookie(response)

        self.assertIn("cids", response.cookies)
        self.assertEqual(response.cookies["cids"][0], f"{self.other_company.id},{self.env.company.id}")
