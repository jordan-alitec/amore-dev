from odoo import models


class ProductActivity(models.Model):
    _inherit = "product.activity"
    # No additional fields; PT fitness-package requirement is controlled
    # solely on the related product.template (`required_fitness_package`).
