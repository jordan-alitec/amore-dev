from odoo import models, fields


class Product(models.Model):
    _inherit = 'product.template'

    package_type = fields.Selection([
        ('credit', 'Credit Package'),
        ('usage', 'Usage Package'),
        ('time', 'Time Package')
    ],
        string="Type of package"
    )
