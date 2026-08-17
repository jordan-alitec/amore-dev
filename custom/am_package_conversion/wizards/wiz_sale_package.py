from odoo import api, fields, models


class WizFilteredProduct(models.TransientModel):
    _inherit = 'wiz.filtered.product'

    def _prepare_vals_add_product(self):
        vals = super(WizFilteredProduct, self)._prepare_vals_add_product()
        # Check if there is a top up conversion
        sale_id = self.wiz_id.sale_id
        top_up_simulator = sale_id.package_simulator_ids.filtered(lambda r: r.is_top_up)
        if top_up_simulator:
            # Get the discount from the credit package
            discount_percent = top_up_simulator.credit_package_id.package_discount
            if discount_percent:
                price = vals.get('price_unit', 0.0)
                vals['price_unit'] = price * (1 - discount_percent / 100.0)
                vals['name'] = f"{vals.get('name', '')}\nIncl. Credit Package Discount: {discount_percent}%"
        return vals
