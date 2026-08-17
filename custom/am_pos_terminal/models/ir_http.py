# -*- coding: utf-8 -*-

from odoo import models
from odoo.http import request


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        if request.session.uid:
            user = self.env.user
            if user.has_group('base.group_user'):
                user._sync_context_pos_terminal()

        result = super().session_info()

        if request.session.uid and self.env.user.has_group('base.group_user'):
            Terminal = self.env['am.pos.terminal']
            user = self.env.user
            terminals = Terminal.search(
                user._am_allowed_terminal_domain_current_env(),
                order='sequence, name',
                limit=200,
            )
            user_context = result.get('user_context') or {}
            result['pos_terminal_switcher'] = {
                'current_id': user_context.get('pos_terminal_id') or False,
                'terminals': [
                    {
                        'id': t.id,
                        'name': t.name,
                        'sequence': t.sequence,
                        'color': t.color or '#6c757d',
                        'company_id': t.company_id.id if t.company_id else False,
                    }
                    for t in terminals
                ],
            }
        return result
