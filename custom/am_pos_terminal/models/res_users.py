# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression


class ResUsers(models.Model):
    _inherit = 'res.users'

    allowed_pos_terminal_ids = fields.Many2many(
        'am.pos.terminal',
        'res_users_am_pos_terminal_rel',
        'user_id',
        'terminal_id',
        string='Allowed POS Terminals',
        domain="[('active', '=', True), ('show_in_odoo', '=', True)]",
        help='If set, the user can sign in only to these terminals. Leave empty to allow any visible terminal.',
    )
    context_pos_terminal_id = fields.Many2one(
        'am.pos.terminal',
        string='POS Terminal',
        domain="[('active', '=', True), ('show_in_odoo', '=', True)]",
        ondelete='set null',
    )

    @api.constrains('context_pos_terminal_id')
    def _check_context_pos_terminal_id(self):
        Terminal = self.env['am.pos.terminal']
        for user in self:
            term = user.context_pos_terminal_id
            if not term:
                continue
            if not term.show_in_odoo:
                raise ValidationError(
                    _('The selected POS terminal is not enabled for display in Odoo.')
                )
            if term.company_id and term.company_id not in user.company_ids:
                raise ValidationError(
                    _('The selected POS terminal must belong to one of your companies.')
                )
            active_ids = Terminal._am_active_company_ids()
            if active_ids and term.company_id and term.company_id.id not in active_ids:
                raise ValidationError(
                    _('The selected POS terminal must belong to a currently active company.')
                )
            allowed = user.allowed_pos_terminal_ids
            if allowed and term not in allowed:
                raise ValidationError(
                    _('The selected POS terminal is not in your allowed terminal list.')
                )

    def _am_allowed_terminal_domain_current_env(self):
        """Domain of switchable terminals for this user in the current active company context."""
        self.ensure_one()
        Terminal = self.env['am.pos.terminal']
        domain = Terminal._am_terminal_domain_current_env()
        if self.allowed_pos_terminal_ids:
            domain = expression.AND([domain, [('id', 'in', self.allowed_pos_terminal_ids.ids)]])
        return domain

    def _sync_context_pos_terminal(self):
        """Drop invalid terminal, then default to first allowed+visible terminal if any."""
        self.ensure_one()
        Terminal = self.env['am.pos.terminal']
        domain = self._am_allowed_terminal_domain_current_env()
        tid = self.context_pos_terminal_id.id
        valid = bool(tid and Terminal.search_count(domain + [('id', '=', tid)]))
        if valid:
            return
        if tid:
            self.sudo().write({'context_pos_terminal_id': False})
        first = Terminal.search(domain, order='sequence, name', limit=1)
        if first:
            self.sudo().write({'context_pos_terminal_id': first.id})
