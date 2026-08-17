from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)



class WizSelectMemberPackage(models.TransientModel):
    _name = 'wiz.select.member.package'
    _description = 'Wizard Select Member Package for conversion'

    sale_id = fields.Many2one('sale.order', string='Sale Order')
    division = fields.Selection(related='sale_id.division')
    line_ids = fields.One2many('wiz.select.member.package.line', 'wiz_id', string='Lines')
    shared_top_up_only = fields.Boolean('Shared Top Up Only', default=False,
                                        help='When True, only shared credit packages are shown and only top-up is allowed.')

    def action_apply_selection(self):
        self.ensure_one()
        line_vals = []

        top_up_line_ids = self.line_ids.filtered(lambda l: l.top_up_selected)
        if top_up_line_ids:
            if len(top_up_line_ids) > 1:
                raise UserError('You can only select one top up package')
            top_up_line = top_up_line_ids[0]
            cp = top_up_line.credit_package_id
            if self.shared_top_up_only:
                explain_text = (
                    f"Shared Top Up conversion\n"
                    f"Source: Credit Package '{cp.name}' (owner: {cp.partner_id.name})\n"
                    f"Shared user: {self.sale_id.partner_id.name}\n"
                    f"Full remaining balance used as top up: {cp.amount:,.2f}"
                )
            else:
                explain_text = (
                    f"Top Up conversion\n"
                    f"Source: Credit Package '{cp.name}'\n"
                    f"Full remaining balance used as top up: {cp.amount:,.2f}"
                )
            vals = (0, 0, {
                'credit_package_id': cp.id,
                'service_package_id': False,
                'package': cp.id,
                'product_id': top_up_line.product_id.id,
                'converted_amount': cp.amount,
                'to_use_with': 'service',
                'is_top_up': True,
                'explain_text': explain_text,
            })
            line_vals.append((5, 0, 0))
            line_vals.append(vals)

        else:

            for rec in self.line_ids.filtered(lambda l: l.credit_selected or l.service_selected):
                amount = rec.service_selected and rec.service_converted_amount or rec.credit_converted_amount
                vals = (0, 0, {
                    'credit_package_id': rec.package_type == 'credit' and rec.credit_package_id.id or False,
                    'service_package_id': rec.package_type == 'service' and rec.service_package_id.id or False,
                    'package': rec.package_type == 'credit' and rec.credit_package_id.id or rec.service_package_id.id,
                    'product_id': rec.product_id.id,
                    'converted_amount': amount,
                    'to_use_with': rec.service_selected and 'service' or 'credit',
                    'explain_text': rec._build_explain_text(rec.service_selected),
                })
                line_vals.append(vals)

                # Remove any top up package conversion if any
                top_up_conversion_ids = self.sale_id.package_simulator_ids.filtered(lambda l: l.is_top_up)
                line_vals += [(3, top_up.id) for top_up in top_up_conversion_ids]

        if not line_vals:
            return
        if top_up_line_ids and self.sale_id.order_line:
            raise UserError('You cannot apply a top up package conversion to a sale order with existing Lines.\nRemove all existing lines and try again.')

        self.sale_id.write({'package_simulator_ids': line_vals})


class WizSelectMemberPackageLine(models.TransientModel):
    _name = 'wiz.select.member.package.line'
    _description = 'Wizard Select Member Package Line for conversion'

    wiz_id = fields.Many2one('wiz.select.member.package', string='Wizard')
    package_type = fields.Selection([('credit', 'C'), ('service', 'S')], string='Package Type')
    owner_id = fields.Many2one('res.partner', string='Package Owner', compute='_compute_owner_id', store=False)
    owner_name = fields.Char(string='Owner', compute='_compute_owner_id', store=False)

    @api.depends('credit_package_id', 'service_package_id')
    def _compute_owner_id(self):
        for rec in self:
            pkg = rec.credit_package_id or rec.service_package_id
            if pkg:
                rec.owner_id = pkg.partner_id
                rec.owner_name = pkg.partner_id.name or ''
            else:
                rec.owner_id = False
                rec.owner_name = ''
    credit_package_id = fields.Many2one('credit.package', string='Credit Package')
    service_package_id = fields.Many2one('service.package', string='Service Package')
    package = fields.Integer('Package')
    product_id = fields.Many2one('product.product', string='Product')
    product_code = fields.Char(related='product_id.default_code', string='Product Code')
    remaining = fields.Float('Remaining')
    purchase_date = fields.Date('Purchase Date', compute='_compute_purchase_date')
    package_description = fields.Char('Description', related='product_id.name')

    @api.depends('credit_package_id', 'service_package_id')
    def _compute_purchase_date(self):
        for rec in self:
            pkg = rec.credit_package_id or rec.service_package_id
            rec.purchase_date = pkg.purchase_date if pkg else False
    service_converted_amount = fields.Float('To Use With Service')
    service_selected = fields.Boolean('service is selected')
    credit_converted_amount = fields.Float('To Use With Credit')
    credit_selected = fields.Boolean('credit is selected')
    top_up_selected = fields.Boolean('Top Up is selected')
    top_up_allowed = fields.Boolean('Top Up Allowed', default=False)

    def button_select_convert_service(self):
        self.ensure_one()
        self.service_selected = not self.service_selected
        self.credit_selected = False
        self.top_up_selected = False
        self.wiz_id.line_ids.write({'top_up_selected': False})

        view_id = self.env.ref('am_package_conversion.wiz_select_member_package_view_form').id
        if self.wiz_id.division != 'wellness':
            view_id = self.env.ref('am_package_conversion.wiz_select_member_package_view_form_simple').id

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Member Package',
            'view_mode': 'form',
            'res_model': 'wiz.select.member.package',
            'view_id': view_id,
            'views': [(view_id, 'form')],
            'target': 'new',
            'res_id': self.wiz_id.id,
        }
        return action

    def button_select_convert_credit(self):
        self.ensure_one()
        self.credit_selected = not self.credit_selected
        self.service_selected = False
        self.top_up_selected = False
        self.wiz_id.line_ids.write({'top_up_selected': False})
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Member Package',
            'view_mode': 'form',
            'res_model': 'wiz.select.member.package',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': self.wiz_id.id,
        }
        return action

    def _build_explain_text(self, use_service):
        """Build a human-readable explanation of how the conversion amount was calculated."""
        self.ensure_one()
        lines = []

        if self.package_type == 'credit':
            cp = self.credit_package_id
            if not use_service:
                # credit → credit (same type)
                lines.append("Conversion type: Credit Package → Credit Package (same type)")
                lines.append(f"Remaining unamortized balance: {cp.unamortized_amount:,.2f}")
            else:
                # credit → service (other type)
                usage_ids = cp.usage_ids.filtered(lambda x: x.state == 'used')
                used_amount = 0.0
                lines.append("Conversion type: Credit Package → Service Package (other type)")
                lines.append(f"Original amount paid: {cp.tendered_amount:,.2f}")
                lines.append("")
                if usage_ids:
                    lines.append("Sessions used (at listed price):")
                    for u in usage_ids:
                        listed_price = u.product_activity_id.default_price
                        line_value = listed_price * u.qty
                        used_amount += line_value
                        usage_date_str = u.usage_date.strftime('%d-%b-%Y') if u.usage_date else 'N/A'
                        lines.append(f"  - {usage_date_str} | {u.product_activity_id.name}: {u.qty} × {listed_price:,.2f} = {line_value:,.2f}")
                    lines.append(f"Total used: {used_amount:,.2f}")
                else:
                    lines.append("Sessions used: none")
                residual = max(0, cp.tendered_amount - used_amount)
                lines.append("")
                lines.append(f"Remaining: {cp.tendered_amount:,.2f} − {used_amount:,.2f} = {residual:,.2f}")

        elif self.package_type == 'service':
            sp = self.service_package_id
            if sp.division == 'fitness':
                vals = sp.fitness_package_conversion_values()
                if vals.get('is_unlimited'):
                    lines.append("Unlimited Session Conversion Explanation:")
                    if vals['remaining_months'] is None:
                        # No end date — package not yet activated
                        lines.append("Package has not been activated (no expiry date set).")
                        lines.append(f"Paid Amount: ${sp.tendered_amount:,.2f} (Net amount paid after item discount)")
                        lines.append(f"Usage Balance Amount: ${vals['remaining_value']:,.2f}")
                    elif vals['remaining_months'] == 0:
                        lines.append("Less than 1 full calendar month remains — conversion value is 0.")
                    else:
                        lines.append(f"Package Duration: {vals['duration']} Months")
                        lines.append(f"Balance Months: {vals['remaining_months']} Months")
                        lines.append(f"Used Months: {vals['used_months']} Months")
                        lines.append(f"Conversion Price: ${vals['conversion_base_price']:,.2f} / Month")
                        lines.append(f"Paid Amount: ${sp.tendered_amount:,.2f} (Net amount paid after item discount)")
                        lines.append(f"Used Amount: {vals['used_months']} Months × ${vals['conversion_base_price']:,.2f} = ${vals['used_amount']:,.2f}")
                        lines.append(f"Usage Balance Amount: ${sp.tendered_amount:,.2f} (Paid Amount) − ${vals['used_amount']:,.2f} (Used Amount) = ${vals['remaining_value']:,.2f}")
                else:
                    lines.append("Conversion type: Fitness Package (Entry-based) → Service Package")
                    lines.append(f"Expiry date: {sp.expiry_date}")
                    lines.append(f"Remaining months (rounded down from today): {vals['remaining_months']}")
                    lines.append(f"Theoretical entries: {vals['remaining_months']} months × 4 = {vals['theoretical_entries']}")
                    lines.append(f"Actual remaining entries: {vals['actual_entries']}")
                    lines.append(f"Effective entries: min({vals['theoretical_entries']}, {vals['actual_entries']}) = {vals['effective_entries']}")
                    lines.append(f"Value per entry: {sp.tendered_amount:,.2f} / {sp.purchased_qty} = {vals['value_per_entry']:,.2f}")
                    lines.append(f"Remaining value: {vals['effective_entries']} × {vals['value_per_entry']:,.2f} = {vals['remaining_value']:,.2f}")
            elif sp.sub_package_id or sp.parent_package_id:
                other_id = sp.sub_package_id or sp.parent_package_id
                remaining_qty = min(other_id.qty, sp.qty)
                main_package_id = sp.parent_package_id or sp
                conversion_price = main_package_id.product_id.conversion_base_price
                used_qty = sp.purchased_qty - remaining_qty
                used_amount = used_qty * conversion_price
                remaining_amount = sp.tendered_amount - used_amount
                lines.append("Conversion type: Service Package (with linked sub/parent) → Service Package")
                lines.append(f"Remaining qty: min({other_id.qty}, {sp.qty}) = {remaining_qty}")
                lines.append(f"Used qty: {sp.purchased_qty} − {remaining_qty} = {used_qty}")
                lines.append(f"Conversion base price: {conversion_price:,.2f}")
                lines.append(f"Used amount: {used_qty} × {conversion_price:,.2f} = {used_amount:,.2f}")
                lines.append(f"Remaining: {sp.tendered_amount:,.2f} − {used_amount:,.2f} = {remaining_amount:,.2f}")
            else:
                remaining_qty = sp.qty
                conversion_price = sp.product_id.conversion_base_price
                used_qty = sp.purchased_qty - remaining_qty
                used_amount = used_qty * conversion_price
                remaining_amount = sp.tendered_amount - used_amount
                lines.append("Conversion type: Service Package → Service Package (same type)")
                lines.append(f"Purchased qty: {sp.purchased_qty}")
                lines.append(f"Remaining qty: {remaining_qty}")
                lines.append(f"Used qty: {sp.purchased_qty} − {remaining_qty} = {used_qty}")
                lines.append(f"Conversion base price: {conversion_price:,.2f}")
                lines.append(f"Used amount: {used_qty} × {conversion_price:,.2f} = {used_amount:,.2f}")
                lines.append(f"Remaining: {sp.tendered_amount:,.2f} − {used_amount:,.2f} = {remaining_amount:,.2f}")

        return "\n".join(lines)

    def button_select_top_up(self):
        self.ensure_one()
        self.top_up_selected = not self.top_up_selected
        other_ids = self.wiz_id.line_ids - self
        other_ids.write({'top_up_selected': False})
        self.wiz_id.line_ids.write({'credit_selected': False, 'service_selected': False})

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Member Package',
            'view_mode': 'form',
            'res_model': 'wiz.select.member.package',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': self.wiz_id.id,
        }
        return action