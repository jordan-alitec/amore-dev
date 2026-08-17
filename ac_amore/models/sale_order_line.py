from odoo import models, fields, api
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # External fields
    package_ids = fields.One2many(comodel_name='amore.package', string="Packages", inverse_name='sale_order_line_id')

    # Model fields
    start_date = fields.Date(string="Start Date", default=date.today())
    end_date = fields.Date(string="End Date")
    balance = fields.Integer(string="Balance")

    @api.model
    def create(self, vals_list):
        # Create Sale Order Line
        sale_order_line = super(SaleOrderLine, self).create(vals_list)

        # Retrieve information about line item and create corresponding package in res.partner
        if sale_order_line.product_template_id.package_type:

            package = self.env['amore.package'].create({
                'sale_order_id': sale_order_line.order_id.id,
                'sale_order_line_id': sale_order_line.id,
                'partner_id': sale_order_line.order_id.partner_id.id,
                'start_date': sale_order_line.start_date,
                'end_date': sale_order_line.end_date,
                'balance': sale_order_line.balance,
                'package_type': sale_order_line.product_template_id.package_type,
            })

        return sale_order_line