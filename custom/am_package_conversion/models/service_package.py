from odoo import api, fields, models
from dateutil.relativedelta import relativedelta
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ServicePackage(models.Model):
    _inherit = 'service.package'

    converted_package_count = fields.Integer('Converted Package Count', compute='_compute_converted_package_count')
    state = fields.Selection(selection_add=[('converted', 'Converted'), ('cancelled',)])

    def show_source_package(self):
        self.ensure_one()
        sale_id = self.sale_id
        conversion_package_ids = self.env['package.conversion'].search([('sale_id', '=', sale_id.id)])
        credit_package_ids = conversion_package_ids.mapped('credit_package_id')
        service_package_ids = conversion_package_ids.mapped('service_package_id')
        res = []
        for rec in credit_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.credit_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_credit_package_id': rec.id,
                'dest_service_package_id': self.id,
                'name': rec.name,
                'type': 'credit',
                'target': 'src',
                'product_id': rec.product_id.id,
                'balance': rec.amount,
                'conversion_amount': conversion_amount,
            }
            res.append(vals)

        for rec in service_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.service_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_service_package_id': rec.id,
                'dest_service_package_id': self.id,
                'name': rec.name,
                'type': 'service',
                'target': 'src',
                'product_id': rec.product_id.id,
                'balance': rec.qty,
                'conversion_amount': conversion_amount,
            }
            res.append(vals)

        if not res:
            return

        record_ids = self.env['wiz.package.summary'].create(res)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Source Packages',
            'view_mode': 'form',
            'res_model': 'wiz.package.summary',
            'views': [(False, 'tree')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action

    def show_destination_package(self):
        self.ensure_one()
        conversion_package_ids = self.env['package.conversion'].search(
            [('service_package_id', '=', self.id), ('state', '=', 'done')])
        if not conversion_package_ids:
            return

        if len(conversion_package_ids) > 1:
            raise UserError('Multiple valid converted packages found - Check with the administrator')

        sale_id = conversion_package_ids[0].sale_id
        if not sale_id:
            return

        credit_package_ids = self.env['credit.package'].search([('sale_id', '=', sale_id.id)])
        service_package_ids = self.env['service.package'].search([('sale_id', '=', sale_id.id)])
        res = []
        for rec in credit_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.credit_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_service_package_id': self.id,
                'dest_credit_package_id': rec.id,
                'name': rec.name,
                'type': 'credit',
                'target': 'dest',
                'product_id': rec.product_id.id,
                'balance': rec.amount,
                'conversion_amount': conversion_amount,
            }
            res.append(vals)

        for rec in service_package_ids:
            conversion_id = conversion_package_ids.filtered(lambda r: r.service_package_id == rec)
            conversion_amount = conversion_id.amount
            vals = {
                'src_service_package_id': self.id,
                'dest_service_package_id': rec.id,
                'name': rec.name,
                'type': 'service',
                'target': 'dest',
                'product_id': rec.product_id.id,
                'balance': rec.qty,
                'conversion_amount': conversion_amount,
            }
            res.append(vals)

        summary_ids = self.env['wiz.package.summary'].create(res)

        action = {
            'type': 'ir.actions.act_window',
            'name': 'Destination Package',
            'view_mode': 'form',
            'res_model': 'wiz.package.summary',
            'views': [(False, 'tree')],
            'target': 'current',
            'domain': [('id', 'in', summary_ids.ids)],
        }
        return action

    def _compute_converted_package_count(self):
        for rec in self:
            rec.converted_package_count = self.env['package.conversion'].search_count(
                ['|', ('service_package_id', '=', rec.id), ('related_service_package_id', '=', rec.id)])

    def calculate_usage_listed_amount(self):
        """ for a singleton, compute the amount of the related usage, using the listed price of the product.activity"""
        self.ensure_one()
        amount = 0
        for usage in self.usage_ids.filtered(lambda r: r.state == 'used'):
            amount += usage.product_activity_id.default_price * usage.  qty
        return amount


    def button_convert_package(self):
        self.ensure_one()
        if not self.allow_conversion():
            raise UserError('Package cannot be converted')

        vals = {
            'current_type': 'service',
            'service_package_id': self.id,
        }

        res_id = self.env['wiz.package.conversion.type'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Convert the Package',
            'view_mode': 'form',
            'res_model': 'wiz.package.conversion.type',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': res_id.id,
        }
        return action

    def show_converted_package(self):
        self.ensure_one()
        record_ids = self.env['package.conversion'].search(['|', ('service_package_id', '=', self.id),
                                                            ('related_service_package_id', '=', self.id)])
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Package Conversion',
            'view_mode': 'form',
            'res_model': 'package.conversion',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        return action

    def allow_conversion(self):
        self.ensure_one()
        if self.expiry_date and self.expiry_date < fields.Date.today():
            return False
        converted_count = self.env['package.conversion'].search_count([('state', '!=', 'cancel'), '|', ('service_package_id', '=', self.id),
                                                                       ('related_service_package_id', '=', self.id)])
        return converted_count == 0

    def fitness_package_conversion_values(self):
        """
        Calculate conversion values for fitness packages.

        Two subtypes are handled:
        - Entry-based: packages with a finite qty of entries (e.g. 10, 20 entries)
        - Unlimited: packages where access is time-based, not entry-based

        Subtype detection (in order):
        1. product_id.unlimited (boolean) — primary source of truth
        2. Fallback: if purchased_qty >= 1000, treat as unlimited.
           (Legacy unlimited packages may lack the unlimited flag on the product;
            purchased_qty >= 1000 is a safe heuristic since no real entry package
            has that many entries.)

        Entry-based calculation:
            - remaining_months = months left until expiry_date (rounded down), min 0
            - theoretical_entries = remaining_months × 4
            - effective_entries = min(theoretical_entries, actual remaining qty)
            - value_per_entry = tendered_amount / purchased_qty
            - remaining_value = effective_entries × value_per_entry

        Unlimited calculation:
            - Not yet activated (no expiry): remaining_value = tendered_amount
            - Less than 1 full month left: remaining_value = 0
            - Otherwise:
                used_months = months from start_date to today (rounded UP)
                used_amount = used_months × product_id.conversion_base_price
                remaining_value = max(tendered_amount − used_amount, 0)
        """
        self.ensure_one()
        if self.division != 'fitness':
            raise UserError('This calculation is only for fitness packages')

        # ── Subtype detection ────────────────────────────────────────────────
        if self.product_id:
            is_unlimited = bool(self.product_id.unlimited)
        else:
            # Fallback: purchased_qty >= 1000 is treated as unlimited
            # (legacy packages may lack the unlimited flag on the product)
            is_unlimited = self.purchased_qty >= 1000

        # Package amount (for accounting - original unamortized amount)
        package_amount = getattr(self, 'unamortized_amount', self.tendered_amount)

        # ── Entry-based package ──────────────────────────────────────────────
        if not is_unlimited:
            ENTRIES_PER_MONTH = 4

            # Remaining months based on expiry_date, rounded DOWN
            if self.expiry_date:
                diff = relativedelta(self.expiry_date, fields.Date.today())
                remaining_months = diff.years * 12 + diff.months
                remaining_months = max(remaining_months, 0)
            else:
                remaining_months = self.qty / ENTRIES_PER_MONTH

            theoretical_entries = remaining_months * ENTRIES_PER_MONTH
            actual_entries = self.qty
            effective_entries = min(theoretical_entries, actual_entries)

            if self.purchased_qty:
                value_per_entry = round(self.tendered_amount / self.purchased_qty, 2)
            else:
                value_per_entry = 0

            remaining_value = effective_entries * value_per_entry

            return {
                'is_unlimited': False,
                'remaining_months': remaining_months,
                'theoretical_entries': theoretical_entries,
                'actual_entries': actual_entries,
                'effective_entries': effective_entries,
                'value_per_entry': value_per_entry,
                'remaining_value': remaining_value,
                'package_amount': package_amount,
            }

        # ── Unlimited package ────────────────────────────────────────────────
        if self.state in ('cancelled', 'converted'):
            raise UserError(
                'Cannot calculate conversion value: the package is already %s.' % self.state
            )

        # End date: prefer extended_date (accounts for penalty days / manual extensions),
        # fall back to expiry_date
        end_date = self.extended_date or self.expiry_date

        if not end_date:
            # Package has not been activated yet (no expiry set) → full value remains
            return {
                'is_unlimited': True,
                'remaining_months': None,
                'used_months': 0,
                'duration': None,
                'remaining_value': self.tendered_amount,
                'package_amount': package_amount,
            }

        today = fields.Date.today()

        # Require at least 1 full calendar month before end_date; otherwise value = 0
        diff_end = relativedelta(end_date, today)
        months_to_end = diff_end.years * 12 + diff_end.months
        if months_to_end < 1:
            return {
                'is_unlimited': True,
                'remaining_months': 0,
                'used_months': None,
                'duration': None,
                'remaining_value': 0,
                'package_amount': package_amount,
            }

        # Duration must be expressed in months
        if not self.product_id or self.product_id.duration_unit != 'month':
            raise UserError(
                'Cannot calculate conversion value: the product duration unit must be set to "month".'
            )
        duration = self.product_id.duration
        if not duration:
            raise UserError(
                'Cannot calculate conversion value: the product duration is not set.'
            )

        # used_months = full + partial months from start_date to today, rounded UP
        if not self.start_date:
            raise UserError(
                'Cannot calculate conversion value: the package has no start date.'
            )
        diff_used = relativedelta(today, self.start_date)
        used_months = diff_used.years * 12 + diff_used.months
        if diff_used.days > 0:
            used_months += 1  # round up: any partial month counts as a full used month

        remaining_months = max(duration - used_months, 0)
        conversion_base_price = self.product_id.conversion_base_price
        used_amount = used_months * conversion_base_price
        remaining_value = max(self.tendered_amount - used_amount, 0)

        return {
            'is_unlimited': True,
            'remaining_months': remaining_months,
            'used_months': used_months,
            'duration': duration,
            'conversion_base_price': conversion_base_price,
            'used_amount': used_amount,
            'remaining_value': remaining_value,
            'package_amount': package_amount,
        }