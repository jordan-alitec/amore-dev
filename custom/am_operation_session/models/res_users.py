from odoo import models, fields, api
from datetime import timedelta
import logging

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    is_api = fields.Boolean(string='Is API User')

    @api.model
    def _update_last_login(self):
        res = super(ResUsers, self)._update_last_login()
        user = self.env.user
        if not user.is_api:
            try:
                user._create_sale_session_if_needed()
            except Exception as e:
                _logger.error(f'Failed to create sale session for user {user.id}: {e}', exc_info=True)
        return res

    def _create_sale_session_if_needed(self):
        self.ensure_one()
        company = self.company_id or self.env.company

        now_utc = fields.Datetime.now()
        today_local = (now_utc + timedelta(hours=8)).date()

        SaleSession = self.env['amore.sale.session'].sudo()
        exists = SaleSession.search_count([
            ('company_id', '=', company.id),
            ('session_date', '=', today_local),
        ])

        if not exists:
            _logger.info(f'_create_sale_session_if_needed: creating session for {company.name} on {today_local}')
            SaleSession.create({
                'session_date': today_local,
                'open_datetime': now_utc,
                'open_by': self.id,
                'company_id': company.id,
            })
