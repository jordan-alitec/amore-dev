# -*- coding: utf-8 -*-

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install', 'am_pos_terminal')
class TestAmPosTerminal(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env['res.company'].create({'name': 'AmPos Test Co A'})
        cls.company_b = cls.env['res.company'].create({'name': 'AmPos Test Co B'})
        cls.terminal_a = cls.env['am.pos.terminal'].create({
            'name': 'Terminal A',
            'company_id': cls.company_a.id,
        })
        cls.terminal_b = cls.env['am.pos.terminal'].create({
            'name': 'Terminal B',
            'company_id': cls.company_b.id,
        })

    def test_terminal_search_respects_active_companies(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User A',
            'login': 'ampos_user_a_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id])],
            'company_id': self.company_a.id,
        })
        Terminal = self.env['am.pos.terminal'].with_user(user)
        visible = Terminal.search([])
        self.assertIn(self.terminal_a, visible)
        self.assertNotIn(self.terminal_b, visible)

    def test_sync_replaces_invisible_terminal_with_first_visible(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User Switch',
            'login': 'ampos_user_sw_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id])],
            'company_id': self.company_a.id,
        })
        # Simulate inconsistent DB state (terminal B not visible for this user).
        self.env.cr.execute(
            'UPDATE res_users SET context_pos_terminal_id = %s WHERE id = %s',
            (self.terminal_b.id, user.id),
        )
        self.env['res.users'].invalidate_model(['context_pos_terminal_id'])
        user = self.env['res.users'].browse(user.id)
        user.with_user(user).with_context(allowed_company_ids=[self.company_a.id])._sync_context_pos_terminal()
        user.invalidate_recordset(['context_pos_terminal_id'])
        self.assertEqual(user.context_pos_terminal_id, self.terminal_a)

    def test_sync_auto_picks_first_when_none(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User Auto',
            'login': 'ampos_user_auto_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id])],
            'company_id': self.company_a.id,
        })
        self.assertFalse(user.context_pos_terminal_id)
        user.with_user(user).with_context(allowed_company_ids=[self.company_a.id])._sync_context_pos_terminal()
        user.invalidate_recordset(['context_pos_terminal_id'])
        self.assertEqual(user.context_pos_terminal_id, self.terminal_a)

    def test_constrains_rejects_wrong_company_terminal(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User C',
            'login': 'ampos_user_c_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id])],
            'company_id': self.company_a.id,
        })
        with self.assertRaises(ValidationError):
            user.write({'context_pos_terminal_id': self.terminal_b.id})

    def test_constrains_rejects_terminal_not_in_active_company_set(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User Active Co',
            'login': 'ampos_user_ac_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id, self.company_b.id])],
            'company_id': self.company_a.id,
        })
        with self.assertRaises(ValidationError):
            user.with_context(allowed_company_ids=[self.company_a.id]).write({
                'context_pos_terminal_id': self.terminal_b.id,
            })

    def test_domain_current_env_filters_by_active_companies(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User Domain',
            'login': 'ampos_user_dom_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id, self.company_b.id])],
            'company_id': self.company_a.id,
        })
        Terminal = self.env['am.pos.terminal'].with_user(user).with_context(
            allowed_company_ids=[self.company_a.id],
        )
        visible = Terminal.search(Terminal._am_terminal_domain_current_env())
        self.assertIn(self.terminal_a, visible)
        self.assertNotIn(self.terminal_b, visible)

    def test_context_get_exposes_pos_terminal_id(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User D',
            'login': 'ampos_user_d_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id])],
            'company_id': self.company_a.id,
        })
        user.write({'context_pos_terminal_id': self.terminal_a.id})
        ctx = self.env['res.users'].with_user(user).context_get()
        self.assertEqual(ctx.get('pos_terminal_id'), self.terminal_a.id)

    def test_constrains_rejects_terminal_not_in_allowed_list(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User Allowed',
            'login': 'ampos_user_allowed_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id, self.company_b.id])],
            'company_id': self.company_a.id,
            'allowed_pos_terminal_ids': [(6, 0, [self.terminal_a.id])],
        })
        with self.assertRaises(ValidationError):
            user.with_context(
                allowed_company_ids=[self.company_a.id, self.company_b.id]
            ).write({'context_pos_terminal_id': self.terminal_b.id})

    def test_sync_auto_picks_first_allowed_terminal(self):
        user = self.env['res.users'].create({
            'name': 'AmPos User Allowed Sync',
            'login': 'ampos_user_allowed_sync_%s' % fields.Datetime.now().microsecond,
            'company_ids': [(6, 0, [self.company_a.id, self.company_b.id])],
            'company_id': self.company_a.id,
            'allowed_pos_terminal_ids': [(6, 0, [self.terminal_b.id])],
        })
        user.with_user(user).with_context(
            allowed_company_ids=[self.company_a.id, self.company_b.id]
        )._sync_context_pos_terminal()
        user.invalidate_recordset(['context_pos_terminal_id'])
        self.assertEqual(user.context_pos_terminal_id, self.terminal_b)
