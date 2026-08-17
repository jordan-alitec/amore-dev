from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        for move in self:
            session = self.env['amore.sale.session'].search([
                ('company_id', '=', move.company_id.id),
                ('session_date', '=', move.date),
            ], limit=1)
            if not session:
                _logger.info(
                    'action_post: no session found for date %s, company %s — auto-creating.',
                    move.date, move.company_id.name,
                )
                session = self.env['amore.sale.session'].sudo().create({
                    'session_date': move.date,
                    'open_datetime': fields.Datetime.now(),
                    'open_by': self.env.user.id,
                    'company_id': move.company_id.id,
                })
            if session.closed:
                raise UserError(_(
                    "The session for %s is closed. Please reopen it before posting entries."
                ) % move.date)
        return super().action_post()
