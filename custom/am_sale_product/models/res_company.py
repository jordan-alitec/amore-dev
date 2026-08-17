from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    stock_outgoing_notification_template_id = fields.Many2one(
        'mail.template',
        string='Product Sales Notification Template',
        domain="[('model_id.model', '=', 'stock.picking')]",
        help='Email template used to notify company email when an outgoing '
             'delivery is created from a product sale order.',
    )
