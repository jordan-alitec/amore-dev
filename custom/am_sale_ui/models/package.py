from odoo import models


class ServicePackage(models.Model):
    _inherit = 'service.package'

    def action_view_sale_order(self):
        self.ensure_one()
        form_view_id = self.env.ref('am_sale_ui.view_sale_order_pos_form').id
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'views': [(form_view_id, 'form')],
            'res_id': self.sale_id.id,
            'target': 'current',
        }


class CreditPackage(models.Model):
    _inherit = 'credit.package'

    def action_view_sale_order(self):
        self.ensure_one()
        form_view_id = self.env.ref('am_sale_ui.view_sale_order_pos_form').id
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'views': [(form_view_id, 'form')],
            'res_id': self.sale_id.id,
            'target': 'current',
        }
