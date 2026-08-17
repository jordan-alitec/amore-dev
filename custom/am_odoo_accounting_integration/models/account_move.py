from odoo import api, fields, models, SUPERUSER_ID
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def daily_invoice_summary(self, date_from, date_to):
        data = {
            'date_from': date_from,
            'date_to': date_to,
        }
        company_ids = self.env['res.company'].search([])
        for company in company_ids:
            partner_name = company.name
            data = {
                'partner_name': partner_name,
                'date': date_from,
                'move_type': 'out_invoice'
            }

            domain = [('company_id', '=', company.id),
                      ('invoice_date', '>=', date_from), ('invoice_date', '<=', date_to),
                      ('move_type', 'in', ['out_invoice', 'out_refund']),
                      ('state', 'in', ['posted'])]

            invoice_ids = self.env['account.move'].with_user(SUPERUSER_ID).search(domain)
            categ_ids = self.env['product.category'].search([])
            line_ids = invoice_ids.mapped('invoice_line_ids')
            line_vals = []
            for categ in categ_ids:
                categ_line_ids = line_ids.filtered(lambda l: l.product_id.categ_id == categ)
                if categ_line_ids:
                    total_amount = sum(categ_line_ids.mapped('price_subtotal'))
                    vals = {
                        'name': categ.name,
                        'account_name': categ.property_account_income_categ_id.code,
                        'qty': 1,
                        'price_unit': total_amount,
                    }
                    line_vals.append(vals)

            data['invoice_line_ids'] = line_vals

        self.env['res.company'].remote_call('account.move', 'daily_invoice_summary', data)
        return