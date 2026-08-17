from odoo import models


class BranchLocker(models.Model):
    _inherit = 'branch.locker'

    def create_order(self, partner_id, qty):
        action = super().create_order(partner_id, qty)
        view_id = self.env.ref('am_sale_ui.view_sale_order_pos_form').id
        action['views'] = [(view_id, 'form')]
        return action
