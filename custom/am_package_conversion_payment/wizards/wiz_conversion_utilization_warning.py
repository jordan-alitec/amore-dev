# -*- coding: utf-8 -*-

from odoo import fields, models


class WizConversionUtilizationWarning(models.TransientModel):
    _name = 'wiz.conversion.utilization.warning'
    _description = 'Package Conversion Utilization Warning'

    sale_id = fields.Many2one('sale.order', string='Sale Order', required=True)
    unapplied_amount = fields.Float(string='Unapplied Amount')

    def action_continue(self):
        """Proceed with payment, skipping this warning."""
        self.ensure_one()
        return self.sale_id.with_context(skip_conversion_warning=True).payment_processing()

    def action_abort(self):
        """Close the warning and return to the sale order."""
        return {'type': 'ir.actions.act_window_close'}
