from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class Product(models.Model):
    _inherit = 'product.product'

    def _get_sale_type(self):
        """
        Returns the sale type of the product
        """
        self.ensure_one()
        if self.detailed_type in ['product', 'consu']:
            type_map = {
                'wellness': 'wellness_product',
                'fitness': 'fitness_product',
                'pt': 'pt_product',
            }

        else:  # service
            type_map = {
                'wellness': 'wellness_package',
                'fitness': 'fitness_package',
                'pt': 'pt_package',
            }
        return type_map.get(self.division, False)

