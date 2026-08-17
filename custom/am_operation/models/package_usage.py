from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta
import pytz
import logging

_logger = logging.getLogger(__name__)

TZ = 8

class PackageUsage(models.Model):
    _name = 'package.usage'
    _description = 'Package Usage'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'id'
    _order = 'start_datetime desc'

    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)
    membership = fields.Char(related='partner_id.membership', string='Membership')

    start_datetime = fields.Datetime(string='Start Date', required=True, tracking=True)
    end_datetime = fields.Datetime(string='End Date')
    usage_date = fields.Date('Usage Date', compute='_compute_usage_date', store=True)
    deduction_date = fields.Date('Deduction Date')

    qty = fields.Float('Quantity', default=1, tracking=True)
    amount = fields.Float('Actual Amount', tracking=True)
    discount_amount = fields.Float('Discount Amount', compute='_compute_amount')
    base_amount = fields.Float('Base Amount', tracking=True)

    package_type = fields.Selection([('credit', 'Credit Package'),
                                     ('service', 'Service Package')], string='Package Type', required=True, default='credit')
    note = fields.Text(string='Note')
    company_code = fields.Char('Branch code')

    product_activity_id = fields.Many2one('product.activity', 'Service', ondelete='restrict', tracking=True)
    credit_package_id = fields.Many2one('credit.package', 'Credit Package', domain="[('partner_id', '=', partner_id)]", ondelete='restrict', tracking=True)
    service_package_id = fields.Many2one('service.package', 'Service Package', domain="[('partner_id', '=', partner_id)]", ondelete='restrict', tracking=True)
    combo_package_id = fields.Many2one('combo.package', 'Combo Package', compute='_compute_combo_package_id')

    credit_package_domain = fields.Binary('Credit Package Domain', compute='_compute_package_domain')
    service_package_domain = fields.Binary('Service Package Domain', compute='_compute_package_domain')
    state = fields.Selection([('draft', 'Draft'), ('used', 'Used'), ('cancelled', 'Cancelled')], string='Status',
                             default='draft', tracking=True)

    employee_id = fields.Many2one('hr.employee', 'Therapist')
    deductor_id = fields.Many2one('hr.employee', 'Deductor')
    deductor = fields.Char(string='Deductor (display)', compute="_compute_deductor")
                           # store=True)
    legacy_ID = fields.Char('ACMS ID')

    @api.depends('deductor_id')
    def _compute_deductor(self):
        for rec in self:
            rec.deductor = rec.deductor_id.display_name if rec.deductor_id else  self.env.ref('base.partner_root').display_name

    @api.depends('credit_package_id', 'service_package_id')
    def _compute_combo_package_id(self):
        for rec in self:
            rec.combo_package_id = rec.credit_package_id.combo_package_id or rec.service_package_id.combo_package_id

    @api.depends('start_datetime')
    def _compute_usage_date(self):
        for rec in self:
            if not rec.start_datetime:
                rec.usage_date = False
                continue
            tz = self.env.context.get('tz') or self.env.user.tz or 'UTC'
            user_tz = pytz.timezone(tz)
            local_dt = pytz.utc.localize(rec.start_datetime).astimezone(user_tz)
            rec.usage_date = local_dt.date()

    @api.depends('amount', 'base_amount')
    def _compute_amount(self):
        for rec in self:
            rec.discount_amount = rec.base_amount - rec.amount

    @api.depends('partner_id', 'package_type', 'product_activity_id')
    def _compute_package_domain(self):
        for rec in self:
            if not rec.partner_id:
                rec.service_package_domain = [('id', 'in', [])]
                rec.credit_package_domain = [('id', 'in', [])]
                continue

            if rec.package_type == 'credit':
                credit_package_ids = rec.partner_id._get_package_activity('credit', rec.product_activity_id)
                rec.credit_package_domain = [('id', 'in', credit_package_ids.ids)]
                rec.service_package_domain = [('id', 'in', [])]
            else:
                service_package_ids = rec.partner_id._get_package_activity('service', rec.product_activity_id)
                rec.service_package_domain = [('id', 'in', service_package_ids.ids)]
                rec.credit_package_domain = [('id', 'in', [])]

    def unlink(self):
        confirmed_ids = self.filtered(lambda r: r.state == 'used')
        if len(confirmed_ids) > 0:
            raise UserError('You cannot delete a confirmed usage')
        return super(PackageUsage, self).unlink()

    def button_confirm(self):
        self.ensure_one()

        if self.state != 'draft':
            raise UserError('Only draft usage can be confirmed')

        if self.package_type == 'credit':
            self._confirm_credit_package()

        if self.package_type == 'service':
            self._confirm_service_package()

        self.state = 'used'

    def _get_package_usage_price(self):
        """
        Compute the amount to be deducted from the credit package. This method is intended to be extended by the
        various modules that handle discount and promotion
        """
        activity_id = self.product_activity_id

        if activity_id.credit_package_discount_disabled:
            return activity_id.default_price

        discounted_price = self.partner_id._get_credit_package_deduction(self.credit_package_id, self.product_activity_id)
        return discounted_price

    def _confirm_credit_package(self):
        if self.credit_package_id.state == 'new':
            self.credit_package_id.action_validate()

        if not self.credit_package_id.state == 'valid':
            raise UserError('Unable to use the credit package %s' % self.credit_package_id.name)

        # Verify the package has not expired by date (guards against the cron not having run yet)
        today = fields.Date.today()
        effective_expiry = self.credit_package_id.compute_expiry_date()
        if effective_expiry and today > effective_expiry:
            raise UserError(
                'Credit package %s expired on %s and cannot be used'
                % (self.credit_package_id.name, effective_expiry)
            )

        if self.amount == 0:        # We can force the amount e.g. with an import/server action / code. Compute the amount only if it is null
            amount = -1 * self.qty * self._get_package_usage_price()
            self.amount = amount
        self.credit_package_id.adjust_amount(self.amount)

    def _confirm_service_package(self):
       
        if self.service_package_id.state == 'new':
            self.service_package_id.action_validate()
        if not self.service_package_id.state in ['valid', 'extended']:
            raise UserError('Unable to use the service package %s' % self.service_package_id.name)

        self.amount = -1 * self.qty
        self.service_package_id.adjust_qty(int(self.amount))

    def button_cancel(self):
        self.ensure_one()
        if self.state == 'draft':
            self.state = 'cancelled'
            return

        if self.state != 'used':
            return

        # if state == 'used'
        self.state = 'cancelled'
        if self.amount == 0:
            return

        amount = self.amount < 0 and -self.amount or 0
        if not amount:
            raise UserError('Amount must be less than 0 (the amount must be a deduction) in order to do a refund')

        if self.package_type == 'credit':
            self.credit_package_id.adjust_amount(amount)
        else:
            service_package = self.service_package_id
            service_package.adjust_qty(int(amount))
            service_package._reset_fitness_dates_if_no_used_usage()
        self.amount = 0


    def button_draft(self):
        self.ensure_one()
        self.state = 'draft'
        self.amount = 0

