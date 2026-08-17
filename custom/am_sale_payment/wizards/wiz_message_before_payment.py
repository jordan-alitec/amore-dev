from odoo import fields, models


class WizMessageBeforePayment(models.TransientModel):
    _name = 'wiz.message.before.payment'
    _description = 'Message Before Payment'

    sale_id = fields.Many2one('sale.order', required=True, ondelete='cascade')

    def action_confirm(self):
        """When embedded (called from Confirm and Pay), skip to payment instead of confirming."""
        if self.env.context.get('embedded'):
            return self.sale_id.payment_processing()
        return self.sale_id.action_confirm()

    def action_abort(self):
        return {'type': 'ir.actions.act_window_close'}
