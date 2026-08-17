from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class CreditPackage(models.Model):
    _name = 'credit.package'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Credit Package'
    _order = 'partner_id, purchase_date desc'
    _rec_name = 'id'

    def _get_default_name(self):
        seq_date = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        code = self.env['ir.sequence'].next_by_code('credit.package', sequence_date=seq_date)
        return code or _("New")

    # Fields common with service package
    name = fields.Char('Reference', default=lambda self: self._get_default_name())
    partner_id = fields.Many2one('res.partner', 'Member', domain=[('customer_rank', '>', 0)])
    membership = fields.Char(related='partner_id.membership', string='Membership')
    allowed_shared_partner_ids = fields.Many2many(
        'res.partner',
        'credit_package_allowed_shared_partner_rel',
        'package_id',
        'partner_id',
        compute='_compute_allowed_shared_partner_ids',
        string='Allowed Shared Partners',
        help='Computed field to store allowed partners for domain filtering',
        store=False
    )

    shared_partner_ids = fields.Many2many(
        'res.partner', 
        'credit_package_allowed_partner', 
        'package_id', 
        'partner_id',
        'Allowed members', 
        domain="[('id', 'in', allowed_shared_partner_ids)]"
    )

    @api.depends('partner_id', 'partner_id.shared_partner_ids')
    def _compute_allowed_shared_partner_ids(self):
        """
        Compute allowed shared partners based on partner_id's shared_partner_ids.
        Only partners in the package owner's friends/family list can be selected.
        """
        for record in self:
            if record.partner_id and record.partner_id.shared_partner_ids:
                record.allowed_shared_partner_ids = record.partner_id.shared_partner_ids
            else:
                record.allowed_shared_partner_ids = False

    @api.onchange('partner_id')
    def _onchange_partner_id_shared_partners(self):
        """
        Clear shared_partner_ids when partner_id changes if they're not in the new partner's list.
        """
        if self.partner_id and self.shared_partner_ids:
            # Remove partners that are not in the new partner's friends/family list
            if self.partner_id.shared_partner_ids:
                invalid_partners = self.shared_partner_ids - self.partner_id.shared_partner_ids
                if invalid_partners:
                    self.shared_partner_ids = self.shared_partner_ids - invalid_partners
            else:
                # If partner has no friends/family, clear all shared partners
                self.shared_partner_ids = False
    product_id = fields.Many2one('product.product', 'Product Package', domain=[('am_type', '=', 'credit')])
    product_code = fields.Char(related='product_id.default_code', string='Product Code')
    product_description = fields.Char(related='product_id.name', string='Product Description')
    purchase_date = fields.Date('Purchase Date')
    start_date = fields.Date('Start Date')
    expiry_date = fields.Date('Expiry Date', tracking=True)
    extended_date = fields.Date('Use by Date', tracking=True, help='Extended Date')
    refunded = fields.Boolean('Refunded', tracking=True, readonly=True)
    refund_date = fields.Date('Refund Date', readonly=True)
    refund_amount = fields.Float('Refund Amount', readonly=True,
                                 help='Amount refunded to the member, computed as tendered amount minus sessions used at catalogue price')
    amount_before_refund = fields.Float('Credit Before Refund', readonly=True,
                                        help='Remaining credit balance at the time of refund, stored for restoration if the refund is cancelled')
    status_before_refund = fields.Char('Status Before Refund')
    origin = fields.Char('Source Document')
    note = fields.Text('Note', tracking=True)
    sale_line_id = fields.Many2one('sale.order.line', 'Sale Line', help='When the package was purchased by customer')
    sale_id = fields.Many2one(related='sale_line_id.order_id', string='Sale Order', readonly=True)
    combo_package_id = fields.Many2one('combo.package', 'Combo Package', ondelete='restrict',
                                       help='If the credit package is part of a combo package')
    checked = fields.Boolean('Checked', default=False)

    state = fields.Selection([
        ('new', 'New'),
        ('valid', 'Valid'),
        ('expired', 'Expired'),
        ('done', 'Done'),
        ('extended', 'Extended'),
        ('cancelled', 'Cancelled')], string='Status', default='new', tracking=True)

    usage_ids = fields.One2many('package.usage', 'credit_package_id', 'Usages',compute="_compute_usage_ids_display")

    origin_duration = fields.Integer('Origin Duration')
    duration_unit = fields.Selection([('day', 'Days'), ('week', 'Weeks'), ('month', 'Months')], string='Duration Unit',
                                     default='month')

    original_amount = fields.Float('Original Credit', tracking=True, help='Value of the package when purchased')    # For customer usage
    tendered_amount = fields.Float('Package Amount', tracking=True, help='Amount paid by customer (incl. conversion)')                # for revenue amortization and for refund
    unamortized_amount = fields.Float('Deferred Amount', tracking=True, help='Amount not yet amortized')
    amount = fields.Float('Remaining Credit', tracking=True, help='Calculated from the original amount')
    expired_amount = fields.Float('Expired Amount', tracking=True, help='Unamortized amount that has been recognised because of the package expiry')

    extension_ids = fields.One2many('credit.package.extension', 'credit_package_id', 'Extension History')

    # Fields Specific to credit package
    package_discount = fields.Float('Package Discount (%)', tracking=True)
    original_free_credit = fields.Float('Original Free Credit', tracking=True)
    free_credit = fields.Float('Free Credit', tracking=True)
    legacy_ID = fields.Char('ACMS ID')
    show_cancelled_usage = fields.Boolean(
        string="Show Cancelled Usage",
        default=False
    )
    usage_ids_display = fields.One2many(
        "package.usage","credit_package_id",
        string="Usages (Filtered)"
    )

    @api.depends("show_cancelled_usage", "usage_ids_display.state")
    def _compute_usage_ids_display(self):
        for rec in self:
            if rec.show_cancelled_usage:
                rec.usage_ids = rec.usage_ids_display
            else:
                rec.usage_ids = rec.usage_ids_display.filtered(lambda l: l.state != "cancelled")

    def _calculate_available_credit(self):
        """
        Return the available credit in the package. By default, it is the sum of the amount and free credit. This
        method is meant to be overridden by the child class, for example, the module am_sale_payment would add a limit
        related to the payment if it is an in-house installment plan.
        """
        self.ensure_one()
        amount = self.amount + self.free_credit
        return amount

    def compute_expiry_date(self):
        """
        Compute the expiry date, taking into account the extended date if any.
        """
        self.ensure_one()
        expiry_date = self.extended_date and max(self.expiry_date, self.extended_date) or self.expiry_date
        return expiry_date

    def button_extend_expiry(self):
        """Update the extended date. It must be after the expiry date."""
        self.ensure_one()

        if self.state not in ['new', 'valid', 'expired']:
            raise UserError('Only packages in New, Valid or Expired status can be extended')

        expiry_date = self.compute_expiry_date()
        vals = {'credit_package_id': self.id,
                'current_expiry_date': expiry_date}

        wiz_id = self.env['wiz.request.extended.date'].create(vals)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Enter extended expiry date',
            'view_mode': 'form',
            'res_model': 'wiz.request.extended.date',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id
        }
        return action

    def action_validate(self):
        self.ensure_one()
        self.write({'state': 'valid'})
        if not self.start_date:
            self.start_date = fields.Date.context_today(self)
            duration_map = {'day': 'days', 'week': 'weeks', 'month': 'months'}
            dct = {duration_map[self.duration_unit]: self.origin_duration}
            duration = relativedelta(**dct) - relativedelta(days=1)
            end_date = self.start_date + duration
            self.expiry_date = end_date
            self.extended_date = end_date
        self._update_combo_package_dates()

    def action_view_booking(self):
        self.ensure_one()
        booking_line_ids = self.booking_line_ids
        record_ids = booking_line_ids.mapped('booking_id')
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Booking',
            'view_mode': 'form',
            'res_model': 'service.booking',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }

        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id

        return action

    def adjust_amount(self, amount):
        """
        If it is a deduction, check that there is sufficient credit in the package.
        if amount < 0: it is a usage (deduction)
        if amount > 0: it is a refund (top up)
        """
        self.ensure_one()
        company_id = self.env.user.company_id
        amount = round(amount, 2)

        # For a deduction
        if amount < 0:
            remaining_credit = self._calculate_available_credit()
            if remaining_credit < -amount:
                raise UserError('Insufficient amount in the package')

            deduction_normal_amount = min(self.amount, -amount)
            deduction_free_amount = -amount - deduction_normal_amount
            self.amount -= deduction_normal_amount

            # A journal entry is created only if there is an amount to amortize
            # Hence if the package is fully amortized (e.g. after 5 years), no JE will be created
            if self.unamortized_amount > 0:
                amount_to_amortize = round(deduction_normal_amount * (self.tendered_amount / self.original_amount), 2)

                # If for any reason, there is not enough unamortized amount, but sufficient credit, we "simply" zero the unamortized amount
                amount_to_amortize = min(amount_to_amortize, self.unamortized_amount)
                self.unamortized_amount -= amount_to_amortize
                company_id.journal_entry_adj_package(self, -amount_to_amortize, note='Usage - Credit Package')

            self.free_credit -= deduction_free_amount

        # For a refund
        if amount > 0:
            refund_free_amount = min(amount, self.original_free_credit - self.free_credit)
            refund_normal_amount = amount - refund_free_amount
            self.amount += refund_normal_amount

            amount_to_amortize = round(refund_normal_amount * (self.tendered_amount / self.original_amount), 2)
            self.unamortized_amount += amount_to_amortize
            company_id.journal_entry_adj_package(self, amount_to_amortize, note='Cancel/Refund - Credit Package')

            self.free_credit += refund_free_amount

        # self.amount += amount
        if self.state == 'new':
            self.action_validate()

        if (self.amount + self.free_credit) <= 0:
            self.write({'state': 'done'})
        else:
            if self.state == 'done' and fields.Date.today() <= self.compute_expiry_date():
                self.write({'state': 'valid'})

    def _get_amortized_amount(self, credit):
        """
        Compute the amount to be amortized for the given credit.
        Note: it does not take into account the free credit, and whether there is sufficient credit in the package.
        """
        self.ensure_one()
        original_credit = self.original_amount
        tendered_amount = self.tendered_amount
        amount = tendered_amount and round(credit / tendered_amount * original_credit, 2) or 0.0
        return amount

    def _update_combo_package_dates(self):
        for record in self:
            if record.combo_package_id and record.state == 'valid':
                combo = record.combo_package_id

                if not combo.start_date:
                    combo.write({
                        'start_date': record.start_date,
                    })

    def _compute_refund_amount(self):
        """
        Compute the refundable amount for a credit package.
        Logic: tendered amount minus the value of sessions already used, priced at catalogue rate
        (without any member discount). The result is capped at 0 — negative values mean the member
        has already consumed more than they paid, so nothing is refunded.
        """
        self.ensure_one()
        used_usages = self.usage_ids_display.filtered(lambda u: u.state == 'used')
        used_at_catalogue = sum(
            u.product_activity_id.default_price * u.qty
            for u in used_usages
        )
        return max(0.0, self.tendered_amount - used_at_catalogue)

    def button_refund(self):
        self.ensure_one()
        if self.refunded:
            raise UserError(_('This package is already refunded.'))
        refundable = self._compute_refund_amount()
        self.write({
            'refunded': True,
            'status_before_refund': self.state,
            'state': 'done',
            'refund_date': fields.Date.context_today(self),
            'refund_amount': refundable,
            'amount_before_refund': self.amount,
            'amount': 0.0,
        })

    def button_cancel_refund(self):
        self.ensure_one()
        if not self.refunded:
            raise UserError(_('This package is not refunded.'))
        self.write({
            'refunded': False,
            'state': self.status_before_refund,
            'status_before_refund': False,
            'refund_date': False,
            'amount': self.amount_before_refund,
            'amount_before_refund': 0.0,
            'refund_amount': 0.0,
        })

    def action_expire(self):
        """
        Set the unamortized amount to zero, and move it to expired amount.
        Add a journal entry to recognize the unamortized amount.
        """
        self.ensure_one()
        if self.state not in ['new', 'valid']:
            raise UserError('Only packages in New or Valid status can be expired')

        if self.unamortized_amount > 0:
            company_id = self.env.user.company_id
            company_id.journal_entry_adj_package(self, -self.unamortized_amount, note='Expiry')
            self.expired_amount += self.unamortized_amount
            self.unamortized_amount = 0.0
        self.state = 'expired'

    def action_cancel_expiry(self):
        """
        Cancel the expiry of a package. Only packages in Expired status can be uncancelled.
        """
        self.ensure_one()
        if self.state != 'expired':
            raise UserError('Only packages in Expired status can be uncancelled')

        today = fields.Date.today()
        if today > self.compute_expiry_date():
            raise UserError('Unauthorised Operation\nExtend the package instead of uncancelling it')

        self.state = 'valid'
        if self.expired_amount > 0:
            self.unamortized_amount += self.expired_amount
            self.expired_amount = 0.0
            company_id = self.env.user.company_id
            company_id.journal_entry_adj_package(self, self.unamortized_amount, note='Cancel Expiry')

    @api.model
    def cron_action_expire_credit_package(self):
        """
        This cron job is run daily to check if there is any credit package that has expired.
        If yes, then set the unamortized amount to zero, and move it to expired amount.
        Add a journal entry to recognize the unamortized amount.

        The effective expiry date is max(expiry_date, extended_date). A package is only expired
        when both the original expiry_date AND the extended_date (if set) are in the past.
        """
        today = fields.Date.today()
        packages = self.search([
            ('state', 'in', ['new', 'valid']),
            ('expiry_date', '<', today),
            '|',
            ('extended_date', '=', False),
            ('extended_date', '<', today),
        ])
        for package in packages:
            package.action_expire()

    def extend_package(self, new_expiry_date, reason=''):
        self.ensure_one()

        old_date = self.compute_expiry_date()
        self.extended_date = new_expiry_date

        # Create extension record
        extension_id = self.env['credit.package.extension'].create({
            'credit_package_id': self.id,
            'extension_date': fields.Date.today(),
            'old_date': old_date,
            'new_date': new_expiry_date,
            'reason': reason or ''
        })
        return extension_id

    def write(self, vals):
        """Override write to handle removal of shared_partner_ids"""
        if 'shared_partner_ids' in vals:
            # Collect all removed partners across all records being updated
            all_removed_partners = self.env['res.partner']
            
            # Store current shared partners for all records before update
            current_shared_map = {record.id: record.shared_partner_ids for record in self}
            
            # Perform the actual write
            result = super(CreditPackage, self).write(vals)
            
            # After write, compare old and new to find removed partners
            for record in self:
                current_shared = current_shared_map.get(record.id, self.env['res.partner'])
                new_shared = record.shared_partner_ids
                removed_partners = current_shared - new_shared
                all_removed_partners |= removed_partners
            
            # Remove removed partners from all packages (excluding current records to avoid recursion)
            if all_removed_partners:
                self._remove_partner_from_all_packages(all_removed_partners, exclude_package_ids=self.ids)
        else:
            result = super(CreditPackage, self).write(vals)
        
        return result

    @api.model
    def _remove_partner_from_all_packages(self, partner_ids, exclude_package_ids=None):
        """
        Remove partners from all service and credit packages' shared_partner_ids
        when they are removed from any package's shared_partner_ids
        
        Args:
            partner_ids: Recordset of partners to remove
            exclude_package_ids: List of package IDs to exclude from removal (to avoid recursion)
        """
        if not partner_ids:
            return
        
        exclude_package_ids = exclude_package_ids or []
        
        # Remove from all service packages
        service_packages = self.env['service.package'].search([
            ('shared_partner_ids', 'in', partner_ids.ids),
            ('id', 'not in', exclude_package_ids)
        ])
        if service_packages:
            for package in service_packages:
                package.shared_partner_ids = package.shared_partner_ids - partner_ids
        
        # Remove from all credit packages (excluding current ones)
        credit_packages = self.env['credit.package'].search([
            ('shared_partner_ids', 'in', partner_ids.ids),
            ('id', 'not in', exclude_package_ids)
        ])
        if credit_packages:
            for package in credit_packages:
                package.shared_partner_ids = package.shared_partner_ids - partner_ids

        _logger.info(f"Removed partners {partner_ids.ids} from all packages (excluding {exclude_package_ids})")

    def action_view_sale_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': self.sale_id.id,
            'target': 'current',
        }