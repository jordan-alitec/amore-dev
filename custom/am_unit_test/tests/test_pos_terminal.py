# -*- coding: utf-8 -*-

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import tagged

from .common import AmUnitTestCase


@tagged("post_install", "-at_install", "am_unit_test")
class TestPosTerminal(AmUnitTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "Am Unit Test Co A"})
        cls.company_b = cls.env["res.company"].create({"name": "Am Unit Test Co B"})
        cls.terminal_a = cls.env["am.pos.terminal"].create(
            {"name": "Terminal A", "company_id": cls.company_a.id}
        )
        cls.terminal_b = cls.env["am.pos.terminal"].create(
            {"name": "Terminal B", "company_id": cls.company_b.id}
        )

    def _make_user(self, name_prefix, company_ids, allowed_terminal_ids=None):
        vals = {
            "name": "%s User" % name_prefix,
            "login": "%s_%s" % (name_prefix, fields.Datetime.now().microsecond),
            "company_id": company_ids[0],
            "company_ids": [(6, 0, company_ids)],
        }
        if allowed_terminal_ids is not None:
            vals["allowed_pos_terminal_ids"] = [(6, 0, allowed_terminal_ids)]
        return self.env["res.users"].create(vals)

    def test_terminal_search_respects_active_companies(self):
        user = self._make_user("ampos_user_a", [self.company_a.id])
        visible = self.env["am.pos.terminal"].with_user(user).search([])
        self.assertIn(self.terminal_a, visible)
        self.assertNotIn(self.terminal_b, visible)

    def test_sync_auto_picks_first_when_none(self):
        user = self._make_user("ampos_user_auto", [self.company_a.id])
        self.assertFalse(user.context_pos_terminal_id)
        user.with_user(user).with_context(allowed_company_ids=[self.company_a.id])._sync_context_pos_terminal()
        user.invalidate_recordset(["context_pos_terminal_id"])
        self.assertEqual(user.context_pos_terminal_id, self.terminal_a)

    def test_constrains_rejects_wrong_company_terminal(self):
        user = self._make_user("ampos_user_c", [self.company_a.id])
        with self.assertRaises(ValidationError):
            user.write({"context_pos_terminal_id": self.terminal_b.id})

    def test_constrains_rejects_terminal_not_in_allowed_list(self):
        user = self._make_user("ampos_user_allowed", [self.company_a.id, self.company_b.id], [self.terminal_a.id])
        with self.assertRaises(ValidationError):
            user.with_context(allowed_company_ids=[self.company_a.id, self.company_b.id]).write(
                {"context_pos_terminal_id": self.terminal_b.id}
            )

    def test_require_context_terminal_id_uses_context(self):
        user = self._make_user("ampos_user_ctx", [self.company_a.id], [self.terminal_a.id])
        terminal_id = self.env["am.pos.terminal"].with_user(user).with_context(
            pos_terminal_id=self.terminal_a.id
        )._am_require_context_terminal_id()
        self.assertEqual(terminal_id, self.terminal_a.id)

    def test_require_context_terminal_id_raises_without_context(self):
        with self.assertRaises(UserError):
            self.env["am.pos.terminal"]._am_require_context_terminal_id()

    def test_sync_prefers_allowed_terminal_when_current_is_invalid(self):
        user = self._make_user(
            "ampos_user_switch",
            [self.company_a.id, self.company_b.id],
            [self.terminal_a.id, self.terminal_b.id],
        )
        self.env.cr.execute(
            "UPDATE res_users SET context_pos_terminal_id = %s WHERE id = %s",
            (self.terminal_a.id, user.id),
        )
        self.env["res.users"].invalidate_model(["context_pos_terminal_id"])
        user = self.env["res.users"].browse(user.id)
        user.write({"allowed_pos_terminal_ids": [(6, 0, [self.terminal_b.id])]})
        user.with_user(user).with_context(
            allowed_company_ids=[self.company_a.id, self.company_b.id]
        )._sync_context_pos_terminal()
        user.invalidate_recordset(["context_pos_terminal_id"])
        self.assertEqual(user.context_pos_terminal_id, self.terminal_b)
