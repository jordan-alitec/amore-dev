import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # @api.model_create_multi
    # def create(self, vals_list):
    #     pickings = super().create(vals_list)
    #     pickings._send_product_sales_notification_email()
    #     return pickings

    def _is_outgoing_from_product_sale(self):
        self.ensure_one()
        if self.picking_type_code != 'outgoing' or not self.sale_id:
            return False
        _logger.warning(f"\n\nhello 2")
        return bool(self.sale_id.order_line.filtered(
            lambda line: not line.display_type
            and line.product_id
            and line.product_id.type in ('product', 'consu')
        ))

    @api.constrains('sale_id', 'picking_type_id')
    def _send_product_sales_notification_email(self):
        for picking in self:
            if not picking._is_outgoing_from_product_sale():
                continue
      
            company = picking.company_id
            template = company.stock_outgoing_notification_template_id
            if not template:
                continue
            if not company.email:
                _logger.info(
                    "Skip product sales notification for picking %s: company email is not configured.",
                    picking.name,
                )
                continue

            try:
                template.sudo().send_mail(
                    picking.id,
                    force_send=True,
                    email_values={'email_to': company.email},
                )
            except Exception:
                _logger.exception(
                    "Failed to send product sales notification for picking %s",
                    picking.name,
                )
