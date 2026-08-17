from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    stock_outgoing_notification_template_id = fields.Many2one(
        'mail.template',
        related='company_id.stock_outgoing_notification_template_id',
        string='Product Sales Notification Template',
        readonly=False,
        domain="[('model_id.model', '=', 'stock.picking')]",
    )
