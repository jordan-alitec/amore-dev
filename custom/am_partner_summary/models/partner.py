from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_view_sale_order(self):
        """
        get the list of all sales orders, across the branches
        """
        self.ensure_one()
        sale_ids = self.env['sale.order'].sudo().search([('partner_id', '=', self.id)])
        create_vals = []
        for rec in sale_ids:
            vals = {
                'partner_id': self.id,
                'sale': rec.id,
                'company': rec.company_id.id,
                'sale_date': rec.date_order,
                'sale_name': rec.name,
                'division': rec.division,
                'untaxed_amount': rec.amount_untaxed,
                'tax_amount': rec.amount_tax,
                'taxed_amount': rec.amount_total,
                'tendered_amount': rec._get_amount_to_tender(),
                'outstanding_amount': rec._get_outstanding(),
                'company_name': rec.company_id.name,
                'state': rec.state,
            }
            create_vals.append(vals)
        res_ids = self.env['wiz.sale.summary'].create(create_vals)

        action = {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership}',
            'view_mode': 'form',
            'res_model': 'wiz.sale.summary',
            'views': [(False, 'tree')],
            'target': 'current',
            'domain': [('id', 'in', res_ids.ids)],
        }
        return action

    def _compute_sale_order_count(self):
        return super(ResPartner, self.sudo())._compute_sale_order_count()
