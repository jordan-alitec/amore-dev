from odoo import api, fields, models


class WizMessageBeforePayment(models.TransientModel):
    _inherit = 'wiz.message.before.payment'

    show_discount_warning = fields.Boolean(compute='_compute_warnings')
    show_commission_warning = fields.Boolean(compute='_compute_warnings')
    show_loyalty_warning = fields.Boolean(compute='_compute_warnings')

    @api.depends('sale_id')
    def _compute_warnings(self):
        for rec in self:
            applicable = rec.sale_id.get_applicable_discounts() if rec.sale_id else {}
            rec.show_discount_warning = any(applicable.values())
            rec.show_commission_warning = bool(rec.sale_id and rec.sale_id._has_missing_commission())
            rec.show_loyalty_warning = bool(rec.sale_id and rec.sale_id.expiring_loyalty_point)
