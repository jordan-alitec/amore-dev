from odoo import models


class SaleFilteredProduct(models.Model):
    _inherit = 'sale.filtered.product'

    def _prepare_vals_add_product(self):
        vals = super()._prepare_vals_add_product()
        top_up_simulator = self.sale_id.package_simulator_ids.filtered(lambda r: r.is_top_up)
        if top_up_simulator:
            discount_percent = top_up_simulator.credit_package_id.package_discount
            if discount_percent:
                vals['price_unit'] = vals.get('price_unit', 0.0) * (1 - discount_percent / 100.0)
                vals['name'] = f"{vals.get('name', '')}\nIncl. Credit Package Discount: {discount_percent}%"
        return vals
