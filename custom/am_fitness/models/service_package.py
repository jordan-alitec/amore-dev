from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)

SGTZ = 8 # Singapore Timezone Offset in hours

class FitnessServicePackage(models.Model):
    _inherit = 'service.package'

    class_booking_ids = fields.One2many('class.booking', 'service_package_id', string='Class Booking')
    available_for_booking = fields.Integer('Qty Available for Booking', compute='_compute_available_for_booking')
    penalty_day = fields.Integer('Penalty Days', help='Total Days lost because of no show for unlimited packages', default=0)
    has_usage = fields.Boolean('Has Usage', compute='_compute_has_usage')

    def _compute_has_usage(self):
        for rec in self:
            rec.has_usage = self.env['package.usage'].search_count([
                ('service_package_id', '=', rec.id),
                ('state', '=', 'used'),
            ]) > 0

    # are these two fields necessary ?
    fitness_package_expiry = fields.Integer('Fitness Package Expiry', help='Days before the package expires')
    fitness_package_expiry_date = fields.Date('Fitness Package Expiry Date', help='Date when the package expires')

    """
    Extension of the service package,
    add the methods and fields needed for the fitness package (which is a subtype of service package)"""

    @api.depends('class_booking_ids')
    def _compute_available_for_booking(self):
        """
        Compute the available for booking field
        :return:
        """
        to_do_ids = self.filtered(lambda x: x.division == 'fitness')
        other_ids = self - to_do_ids
        other_ids.available_for_booking = 0

        for record in to_do_ids:
            domain = [('state', 'in', ['booked', 'show_up', 'waiting_list']), ('service_package_id', '=', record.id)]
            confirmed_booking_count = self.env['class.booking'].sudo().search_count(domain)
            record.available_for_booking = record.qty - confirmed_booking_count

    @api.depends('expiry_date', 'penalty_day', 'additional_days')
    def _compute_extended_date(self):
        """Extend the compute extended date to include penalty days for fitness packages"""
        for rec in self:
            if rec.division == 'fitness':
                if rec.expiry_date:
                    total_days = rec.additional_days - rec.penalty_day
                    rec.extended_date = rec.expiry_date + timedelta(days=total_days)
                else:
                    rec.extended_date = 0
            else:
                super(FitnessServicePackage, rec)._compute_extended_date()


    def action_manual_extension(self):
        """Open manual extension wizard for fitness packages"""
        self.ensure_one()
        if not self.env.user.has_group('am_view_access.cap_package_extension_manage'):
            raise AccessError(self.env._('You do not have access to manual package extensions.'))
        if self.division != 'fitness':
            raise UserError('Manual extension is only available for fitness packages')
        
        view = self.env.ref('am_fitness.view_wiz_manual_package_extension')
        ctx = {
            'default_partner_id': self.partner_id.id,
            'default_package_type': 'service',
            'default_service_package_id': self.id,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manual Package Extension',
            'res_model': 'wiz.manual.package.extension',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': ctx,
        }

    def action_reassign_deduction(self):
        """Open the wizard to reassign deductions from this package to another fitness package."""
        self.ensure_one()
        if not self.env.user.has_group('am_view_access.cap_package_extension_manage'):
            raise AccessError(self.env._('You do not have access to reassign package deductions.'))
        if self.division != 'fitness':
            raise UserError('Reassign deductions is only available for fitness packages.')

        view = self.env.ref('am_fitness.view_wiz_reassign_deduction_form')
        ctx = {
            'default_source_package_id': self.id,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Reassign Deductions',
            'res_model': 'wiz.reassign.deduction',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': ctx,
        }

    def update_penalty_days(self):
        """
        from a recordset of service package, compute the number of penalty days from the related package usage.
        Update the penalty days field in the service package, and the fitness_package_expiry field
        """
        for rec in self.filtered(lambda r: r.division == 'fitness' and r.state in ['valid', 'new'] and r.qty>5000):
            usage_ids = rec.usage_ids.filtered(lambda r: r.penalty_day > 0 and r.state == 'used')
            if not usage_ids:
                rec.penalty_day = 0
                rec.fitness_package_expiry_date = rec.expiry_date
                continue

            total_penalty_days = sum(usage_ids.mapped('penalty_day'))
            rec.penalty_day = total_penalty_days
            rec.fitness_package_expiry_date = rec.expiry_date - timedelta(days=total_penalty_days)

    def transfer_usages_to(self, destination, from_date, to_date):
        """Transfer used package.usage records from self to destination for the date range,
        in chronological order, stopping when destination has insufficient qty.
        Resets self to New (dates cleared) if no remaining usages after transfer.
        Returns the moved usage recordset."""
        self.ensure_one()
        destination.ensure_one()

        usages = self.env['package.usage'].search([
            ('service_package_id', '=', self.id),
            ('state', '=', 'used'),
            ('deduction_date', '>=', from_date),
            ('deduction_date', '<=', to_date),
        ], order='deduction_date asc')

        moved = self.env['package.usage']
        user_name = self.env.user.display_name or self.env.user.name
        today_str = str(fields.Date.context_today(self))

        for usage in usages:
            amount = int(usage.amount)
            if amount < 0 and destination._calculate_available_qty() < abs(amount):
                break
            if amount:
                self.adjust_qty(-amount)
            usage.service_package_id = destination.id
            if amount:
                destination.adjust_qty(amount)
            usage.message_post(
                body=f'Deduction reassigned from {self.display_name} to {destination.display_name} by {user_name} on {today_str}.'
            )
            moved |= usage

        if not moved:
            return moved

        moved_ids = moved.ids
        bookings = self.env['class.booking'].search([('package_usage_id', 'in', moved_ids)])
        if bookings:
            bookings.write({'service_package_id': destination.id})
        gym_usages = self.env['gym.usage'].search([('package_usage_id', 'in', moved_ids)])
        if gym_usages:
            gym_usages.write({'service_package_id': destination.id})

        start_dt = datetime.combine(from_date, datetime.min.time()) - timedelta(hours=SGTZ)
        end_dt = datetime.combine(to_date, datetime.max.time()) - timedelta(hours=SGTZ)
        gym_logs = self.env['gym.entry.log'].search([
            ('service_package_id', '=', self.id),
            ('entry_time', '>=', start_dt),
            ('entry_time', '<=', end_dt),
        ])
        if gym_logs:
            gym_logs.write({'service_package_id': destination.id})

        (self | destination).update_penalty_days()

        remaining_usages = self.env['package.usage'].search([
            ('service_package_id', '=', self.id),
            ('state', '=', 'used'),
        ], order='deduction_date asc')

        if not remaining_usages:
            self.write({
                'start_date': False,
                'expiry_date': False,
                'additional_days': 0,
                'penalty_day': 0,
                'state': 'new',
            })
            self.message_post(body='Package reset to New: no remaining deductions after reassignment.')
        else:
            new_start = remaining_usages[0].deduction_date
            if self.duration_unit == 'month':
                new_expiry = new_start + relativedelta(months=self.origin_duration)
            elif self.duration_unit == 'week':
                new_expiry = new_start + timedelta(weeks=self.origin_duration)
            else:
                new_expiry = new_start + timedelta(days=self.origin_duration)
            if self.origin_duration:
                new_expiry -= timedelta(days=1)
            self.write({
                'start_date': new_start,
                'expiry_date': new_expiry,
                'additional_days': 0,
            })
            self.message_post(
                body=(
                    f'Package dates adjusted after reassignment: '
                    f'Start Date = {new_start} (earliest remaining deduction). '
                    f'Expiry Date = {new_start} + {self.origin_duration} {self.duration_unit}(s) = {new_expiry} '
                    f'(extended date recomputed automatically from expiry date).'
                )
            )

        return moved

    def get_same_day_package_usage(self, deduction_datetime=None, trainer_id=False):
        """
        Given a date, check if there is any package usage for the same day (for the current service package).
        The package usage should have qty = 1. qty == 1 means that the package is an actual usage vs it is a penalty (where penalty_day > 0 and qty == 0)
        If none, create a new one and return in draft state
        """
        self.ensure_one()
        if not deduction_datetime:
            deduction_datetime = fields.Datetime.now()

        deduction_date = (deduction_datetime + timedelta(hours=SGTZ)).date()
        domain = [('package_type', '=', 'service'),
                  ('service_package_id', '=', self.id),
                  ('deduction_date', '=', deduction_date), ('state', 'in', ['used', 'draft']), ('qty', '=', 1)]
        package_usage_ids = self.env['package.usage'].search(domain)
        package_usage_id = package_usage_ids and package_usage_ids[0] or False

        if not package_usage_id:
            vals = self.fitness_package_usage_prepare_vals(deduction_datetime=deduction_datetime)
            vals['qty'] = 1
            package_usage_id = self.env['package.usage'].create(vals)
            package_usage_id.trainer_id = trainer_id
       

        return package_usage_id

    def fitness_package_usage_prepare_vals(self, deduction_datetime=None):
        """
        Prepare the values for the package usage for the fitness App
        note: the company code should be created by the calling function, because in this function, we don't have
        access to the company code
        :return:
        """
        self.ensure_one()
        deduction_datetime = deduction_datetime or fields.Date.now()
        vals = {
            'partner_id': self.partner_id.id,
            'start_datetime': deduction_datetime,
            'package_type': 'service',
            'is_fitness': True,
            'qty': 0,
            # 'company_code': self.env.company_id.name,
            'product_activity_id': False,
            'credit_package_id': False,
            'deduction_date': (deduction_datetime + timedelta(hours=SGTZ)).date(),
            'service_package_id': self.id,
            'employee_id': False,
            'deductor_id': False,
        }
        return vals
    
    def button_upgrade_package(self):
        """Open wizard to confirm package upgrade"""
        self.ensure_one()
        if self.division != 'fitness':
            raise UserError('Package upgrade is only available for fitness packages.')

        if self.state not in ['new', 'valid', 'extended']:
            raise UserError('Only packages in New, Valid or Extended state can be upgraded.')

        if self.product_id.duration_unit != 'month':
            raise UserError('Only packages with duration in months can be upgraded.')

        # Only allow Multi-Branch upgrade (Unlimited single club -> Multi club)
        if not (self.product_id.unlimited and self.usage_branch_ids and self.product_id.multi_branch_product_tmpl_id):
             raise UserError('No upgrade path available for this package. Only Unlimited Single Club packages with specific branches can be upgraded to Multi-Branch.')

        view = self.env.ref('am_fitness.view_wiz_fitness_package_upgrade_confirm_form')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Confirm Package Upgrade',
            'res_model': 'wiz.fitness.package.upgrade.confirm',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': {
                'default_service_package_id': self.id,
            },
        }



    def _get_remaining_months(self):
        """Calculate remaining months based on expiry date, rounded up"""
        self.ensure_one()
        if not self.extended_date:
            return 0
        
        diff = relativedelta(self.extended_date, fields.Date.today())
        months = diff.years * 12 + diff.months
        if diff.days > 0:
            months += 1
        return max(months, 0)

    def _get_upgrade_sale_line_vals(self, admin_fee=None):
        """Prepare sale order line values for the upgrade (Multi-Branch only)"""
        self.ensure_one()

        # Retrieve upgrade fee product from configuration
        upgrade_fee_product_id = self.env['ir.config_parameter'].sudo().get_param('fitness.upgrade.fee')
        if not upgrade_fee_product_id:
            raise UserError('Upgrade fee product is not configured. Please configure it in Settings.')

        upgrade_fee_product = self.env['product.product'].browse(int(upgrade_fee_product_id))
        if not upgrade_fee_product.exists():
            raise UserError('The configured upgrade fee product does not exist.')

        # Retrieve upgrade admin fee product from configuration
        admin_fee_product_id = self.env['ir.config_parameter'].sudo().get_param('fitness.upgrade.admin.fee')
        admin_fee_product = None
        if admin_fee_product_id:
            admin_fee_product = self.env['product.product'].browse(int(admin_fee_product_id))
            if not admin_fee_product.exists():
                admin_fee_product = None

        product_line_vals = []
        remaining_months = self._get_remaining_months()

        # Type 1: Unlimited single club → Unlimited multi club
        # Price = upgrade_fee × remaining_months (admin fee added separately below)
        product_tmpl_id = self.product_id.multi_branch_product_tmpl_id
        if not product_tmpl_id:
            raise UserError('The current package does not have a multi-branch product configured.')

        multi_branch_product_id = product_tmpl_id.product_variant_id
        upgrade_price = upgrade_fee_product.list_price * remaining_months
        name = f'Upgrade to Multi-Branch from {self.product_id.name}\nRemaining Duration: {remaining_months} months\nMonthly Rate: {upgrade_fee_product.list_price}'

        product_line_vals.append((0, 0, {
            'product_id': multi_branch_product_id.id,
            'name': name,
            'product_uom_qty': 1,
            'price_unit': upgrade_price,
        }))

        # Add admin fee line if configured, using the overridden amount when provided
        if admin_fee_product:
            admin_fee_price = admin_fee if admin_fee is not None else admin_fee_product.list_price
            product_line_vals.append((0, 0, {
                'product_id': admin_fee_product.id,
                'product_uom_qty': 1,
                'price_unit': admin_fee_price,
            }))

        return product_line_vals

    def execute_upgrade(self, admin_fee=None):
        """Execute the package upgrade and create the sale order"""
        self.ensure_one()

        # Validation
        if self.division != 'fitness':
            raise UserError('Package upgrade is only available for fitness packages.')

        if self.state not in ['new', 'valid', 'extended']:
            raise UserError('Only packages in New, Valid or Extended state can be upgraded.')

        if self.product_id.duration_unit != 'month':
            raise UserError('Only packages with duration in months can be upgraded.')

        # Only Type 1: Unlimited single club -> Multi club (simple sale order)
        if not (self.product_id.unlimited and self.usage_branch_ids and self.product_id.multi_branch_product_tmpl_id):
             raise UserError('No upgrade path available for this package.')

        product_line_vals = self._get_upgrade_sale_line_vals(admin_fee=admin_fee)

        sale_vals = {
            'partner_id': self.partner_id.id,
            'company_id': self.env.company.id,
            'upgraded_package_id': self.id,
            'order_line': product_line_vals,
        }

        sale_id = self.env['sale.order'].create(sale_vals)

        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'view_mode': 'form',
            'res_model': 'sale.order',
            'views': [(self.env.ref('am_sale_ui.view_sale_order_pos_form').id, 'form')],
            'target': 'current',
            'res_id': sale_id.id,
        }




