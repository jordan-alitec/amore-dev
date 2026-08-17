from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def daily_invoice_summary(self, data):
        """
        data = {
        'partner_name': branch_name,
        'date': date,
        'line_ids': {
            'name': Char (e.g.: product sales, package sales, session sales etc..),
            'account_name': GL account code
            'qty': qty,
            'price_unit': price_unit
            'tax_code': tax code
            }
        }
        """
        partner_name = data.get('partner_name')
        partner_id = self.env['res.partner'].search([('name', '=', partner_name)], limit=1)

        if not partner_id:
            raise UserError(f'Partner {partner_name} not found')

        vals = {
            'partner_id': partner_id.id,
            'invoice_date': data.get('date'),
            'move_type': 'out_invoice',
        }

        invoice_line_ids = []
        for line in data.get('invoice_line_ids'):
            account_code = line.get('account_name')
            account_id = self.env['account.account'].search([('code', '=', account_code)], limit=1)
            if not account_id:
                raise UserError(f'Account {account_code} not found')

            line_vals = (0, 0,{
                'name': line.get('name'),
                'account_id': account_id.id,
                'quantity': line.get('qty'),
                'price_unit': line.get('price_unit'),
            })
            invoice_line_ids.append(line_vals)

        vals['invoice_line_ids'] = invoice_line_ids
        self.env['account.move'].create(vals)

        return {'status': 'success'}