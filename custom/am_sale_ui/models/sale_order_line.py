from odoo import models, fields, api

class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    pos_display = fields.Text('POS Display', compute='_compute_pos_display')
    line_commission_display = fields.Text('Commission Display', compute='_compute_line_commission_display')

    line_commission_display = fields.Text(
        'Commission Display',
        compute='_compute_line_commission_display',
    )

    @api.depends('product_id.default_code', 'product_id.name', 'product_uom_qty', 'price_unit', 'display_type', 'name')
    def _compute_pos_display(self):
        for rec in self:
            if rec.display_type == 'line_section':
                rec.pos_display = rec.name
                continue

            code = rec.product_id.default_code or ''
            name = rec.product_id.name or ''
            qty = rec.product_uom_qty

            line1 = f"{qty} x ({code}) - {name}" if code else f"{qty} x {name}"

            currency_symbol = rec.currency_id.symbol or ''
            price = rec.price_unit
            lines = [line1]

            sale_description = (rec.name or '').strip()
            product_descriptions = {
                (rec.product_id.display_name or '').strip(),
                (rec.product_id.name or '').strip(),
                line1.strip(),
            }
            if code:
                product_descriptions.add(f"({code}) - {name}".strip())
                product_descriptions.add(f"[{code}] {name}".strip())
            if sale_description and sale_description not in product_descriptions:
                lines.append(f"     {sale_description}")

            lines.append(f"     Unit Price: {currency_symbol} {price:,.2f}")
            rec.pos_display = "\n".join(lines)

    @api.depends(
        'product_id.default_code',
        'product_id.name',
        'product_uom_qty',
        'price_unit',
        'display_type',
        'name',
        'consultant_1_id',
        'consultant_2_id',
    )
    def _compute_line_commission_display(self):

        for rec in self:
            if rec.display_type == 'line_section':
                rec.line_commission_display = rec.name
                continue

            code = rec.product_id.default_code or rec.product_id.name or ''
            qty = rec.product_uom_qty
            currency_symbol = rec.currency_id.symbol or ''
            price = rec.price_unit

            line1 = f"{qty} x {code},   {currency_symbol} {price:,.2f}"

            consultant_names = []

            if rec.consultant_1_id:
                consultant_names.append(rec.consultant_1_id.name)

            if rec.consultant_2_id:
                consultant_names.append(rec.consultant_2_id.name)

            line2 = ', '.join(consultant_names)

            rec.line_commission_display = (
                f"{line1}\n{line2}" if line2 else line1
            )
