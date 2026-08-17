from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    required_fitness_package = fields.Boolean(
        string="Require Fitness Package",
        help=(
            "If enabled, members must also have a valid fitness package in order "
            "to book or check in to Personal Trainer sessions that use this product."
        ),
        default=True,
    )

