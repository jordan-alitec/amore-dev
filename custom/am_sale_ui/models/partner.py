from odoo import models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_create_sale_order(self):
        self.ensure_one()
        view_id = self.env.ref('am_sale_ui.view_sale_order_pos_form').id
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'views': [(view_id, 'form')],
            'target': 'current',
            'context': {
                'default_partner_id': self.id,
            },
        }
