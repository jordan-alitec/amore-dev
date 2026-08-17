# -*- coding: utf-8 -*-

import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    amore_force_logout_at = fields.Datetime(
        string='Amore Force Logout At',
        copy=False,
        help='Technical timestamp used to invalidate existing browser sessions.',
    )

    def _get_session_token_fields(self):
        fields_set = super()._get_session_token_fields()
        fields_set.add('amore_force_logout_at')
        return fields_set

    def _cron_force_logout_all_users(self):
        now = fields.Datetime.now()
        users = self.sudo().search([('active', '=', True)])
        users.write({'amore_force_logout_at': now})
        self.clear_caches()
        _logger.info('Forced logout for %s active user(s) at %s.', len(users), now)
        return True
