from odoo import models, fields, api


class Package(models.Model):
    _name = "amore.package"
    _description = "Amore's Packages"

    # External fields
    sale_order_id = fields.Many2one(comodel_name='sale.order', string="Sale Order ID", ondelete='cascade')
    sale_order_line_id = fields.Many2one(comodel_name='sale.order.line', string='Order line ID', ondelete='cascade')
    partner_id = fields.Many2one(comodel_name='res.partner', string='Contact', ondelete='cascade')

    # Package related field
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End date')
    balance = fields.Integer(string='Balance')
    package_type = fields.Char(string='Type of package')

    # Odoo fields
    active = fields.Boolean(string="Active", default=True)

