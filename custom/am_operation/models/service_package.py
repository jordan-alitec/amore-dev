from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class ServicePackage(models.Model):
    _name = 'service.package'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Service Package'
    _order = 'partner_id, purchase_date desc'
    _rec_name = 'id'

    def _get_default_name(self):
        seq_date = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        code = self.env['ir.sequence'].next_by_code('service.package', sequence_date=seq_date)
        return code or _("New")

    def _format_display_name(self):
        self.ensure_one()
        package_id = self.id or _("New")
        product = self.product_id
        product_code = product.default_code or product.product_tmpl_id.default_code or product.name or '-'
        start_date = fields.Date.to_string(self.start_date) if self.start_date else '-'
        end_date = self.extended_date or self.expiry_date
        end_date = fields.Date.to_string(end_date) if end_date else '-'
        return f'PKG ID {package_id} | {product_code} [{start_date} - {end_date}]'

    def name_get(self):
        return [(record.id, record._format_display_name()) for record in self]

    @api.depends('product_id', 'product_id.default_code', 'product_id.name', 'start_date', 'extended_date', 'expiry_date')
    def _compute_display_name(self):
        for record in self:
            record.display_name = record._format_display_name()

    # Fields common with credit package
    name = fields.Char('Reference', default=lambda self: self._get_default_name())
    partner_id = fields.Many2one('res.partner', 'Member', domain=[('customer_rank', '>', 0)], tracking=True)
    membership = fields.Char(related='partner_id.membership', string='Membership')
    allowed_shared_partner_ids = fields.Many2many(
        'res.partner',
        'service_package_allowed_shared_partner_rel',
        'package_id',
        'partner_id',
        compute='_compute_allowed_shared_partner_ids',
        string='Allowed Shared Partners',
        help='Computed field to store allowed partners for domain filtering',
        store=False
    )

    shared_partner_ids = fields.Many2many(
        'res.partner', 
        'service_package_allowed_partner', 
        'package_id', 
        'partner_id',
        'Allowed members', 
        domain="[('id', 'in', allowed_shared_partner_ids)]",
        tracking=True
    )

    not_extendable = fields.Boolean('Not Extendable', related='product_id.not_extendable')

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
    product_id = fields.Many2one('product.product', 'Product', domain=[('am_type', '=', 'service')], tracking=True)
    product_code = fields.Char(related='product_id.default_code', string='Product Code')
    product_description = fields.Char(related='product_id.name', string='Product Description')
    purchase_date = fields.Date('Purchase Date', tracking=True)
    start_date = fields.Date('Start Date', tracking=True)
    expiry_date = fields.Date('Expiry Date', tracking=True)
    additional_days = fields.Integer('Additional Days', tracking=True,
                                     help='Number of days added to the validity (to the extended date)')
    extended_date = fields.Date('Used by Date', tracking=True, compute='_compute_extended_date', store=True, help='Extended Date')
    refunded = fields.Boolean('Refunded', tracking=True, readonly=True)
    refund_date = fields.Date('Refund Date', readonly=True)
    refund_qty = fields.Integer('Refund Qty', readonly=True)
    status_before_refund = fields.Char('Status Before Refund')

    @api.depends('expiry_date', 'additional_days')
    def _compute_extended_date(self):
        for record in self:
            if record.expiry_date and record.additional_days:
                record.extended_date = record.expiry_date + relativedelta(days=record.additional_days)
            else:
                record.extended_date = record.expiry_date

    origin_duration = fields.Integer('Origin Duration', tracking=True,)
    duration_unit = fields.Selection([('day', 'Days'), ('week', 'Weeks'), ('month', 'Months')], string='Duration Unit',
                                     default='month')

    origin = fields.Char('Source Document', help='Sale Order or Credit Package', tracking=True)
    note = fields.Text('Note', tracking=True)
    sale_line_id = fields.Many2one('sale.order.line', 'Sale Line')
    sale_id = fields.Many2one(related='sale_line_id.order_id', string='Sale Order', readonly=True)
    combo_package_id = fields.Many2one('combo.package', 'Combo Package', ondelete='restrict',
                                       help='If the service package is part of a combo package')
    checked = fields.Boolean('Checked', default=False)

    state = fields.Selection([
        ('new', 'New'),
        ('valid', 'Valid'),
        ('expired', 'Expired'),
        ('done', 'Done'),
        ('extended', 'Extended'),
        ('cancelled', 'Cancelled')], string='Status', default='new', tracking=True)

    usage_ids = fields.One2many('package.usage', 'service_package_id', 'Usages', compute="_compute_usage_ids_display")

    original_amount = fields.Float('Original Credit (deprecated)', tracking=True, help='Value of the package when purchased')
    amount = fields.Float('Remaining Credit (Deprecated)', help='Calculated from the original amount', tracking=True)

    tendered_amount = fields.Float('Package Amount', tracking=True, help='Amount paid by customer')                # For revenue amortization and for refund
    unamortized_amount = fields.Float('Deferred Amount', tracking=True, help='Amount not yet amortized')
    expired_amount = fields.Float('Expired Amount', tracking=True, help='Unamortized amount that has been recognised because of the package expiry')

    extension_ids = fields.One2many('service.package.extension', 'service_package_id', 'Extension History')

    # Fields specific to Service Package
    sub_package_id = fields.Many2one('service.package', 'Sub Package', tracking=True, help='For a parent package only. Empty for a sub package')
    parent_package_id = fields.Many2one('service.package', 'Parent Package', tracking=True, help='For a sub package only. Empty for a parent package')
    purchased_qty = fields.Integer('Purchased Qty', tracking=True)
    qty = fields.Integer('Remaining Quantity', tracking=True)
    reservation_ids = fields.One2many('service.package.reservation', 'package_id', 'Reservation')
    division = fields.Selection(related='product_id.division', string='Division', store=True)
    qty_unit = fields.Selection(related='product_id.qty_unit', string='Qty Unit')

    class_period_type = fields.Selection([
        ('normal', 'Normal'),
        ('non_peak', 'Non Peak')
    ], string='Class Period Type', default='normal', help='Normal: Peak period class. Non Peak: Non-peak period class.')
    peak_periods = fields.Boolean('Peak')  # Deprecated: Use class_period_type instead

    # Fields used only for fitness and PT, to manage suspension
    # suspension_date_from = fields.Date('Suspension From', tracking=True)
    # suspension_date_to = fields.Date('Suspension To', tracking=True)

    show_filter = fields.Boolean('Show Filter', compute='_compute_show_filter')
    legacy_ID = fields.Char('ACMS ID', tracking=True)
    show_cancelled_usage = fields.Boolean(
        string="Show Cancelled Usage",
        default=False
    )
    usage_ids_display = fields.One2many(
        "package.usage","service_package_id",
        string="Usages (Filtered)"
    )

    usage_branch_ids = fields.Many2many('res.company', string='Usage Branch', tracking=True,)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to handle shared_partner_ids"""
        return super(ServicePackage, self).create(vals_list)

    def write(self, vals):
        """Override write to handle removal of shared_partner_ids"""
        if 'shared_partner_ids' in vals:
            # Collect all removed partners across all records being updated
            all_removed_partners = self.env['res.partner']
            
            # Store current shared partners for all records before update
            current_shared_map = {record.id: record.shared_partner_ids for record in self}
            
            # Perform the actual write
            result = super(ServicePackage, self).write(vals)
            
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
            result = super(ServicePackage, self).write(vals)
        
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
        
        # Remove from all service packages (excluding current ones)
        service_packages = self.env['service.package'].search([
            ('shared_partner_ids', 'in', partner_ids.ids),
            ('id', 'not in', exclude_package_ids)
        ])
        if service_packages:
            for package in service_packages:
                package.shared_partner_ids = package.shared_partner_ids - partner_ids
        
        # Remove from all credit packages
        credit_packages = self.env['credit.package'].search([
            ('shared_partner_ids', 'in', partner_ids.ids),
            ('id', 'not in', exclude_package_ids)
        ])
        if credit_packages:
            for package in credit_packages:
                package.shared_partner_ids = package.shared_partner_ids - partner_ids
        
        _logger.info("Shared package partner cleanup completed")

    @api.depends("show_cancelled_usage", "usage_ids_display.state")
    def _compute_usage_ids_display(self):
        for rec in self:
            if rec.show_cancelled_usage:
                rec.usage_ids = rec.usage_ids_display
            else:
                rec.usage_ids = rec.usage_ids_display.filtered(lambda l: l.state != "cancelled")

    def _compute_show_filter(self):
        to_show_ids = self.filtered(lambda r: r.parent_package_id or r.sub_package_id)
        to_show_ids.show_filter = True
        other_ids = self - to_show_ids
        other_ids.show_filter = False

    def _get_effective_duration(self):
        self.ensure_one()
        duration = self.origin_duration or self.product_id.duration
        duration_unit = self.duration_unit or self.product_id.duration_unit
        return duration, duration_unit

    def _calculate_expiry_date_from_start(self):
        self.ensure_one()
        if not self.start_date:
            return False

        duration, duration_unit = self._get_effective_duration()
        if not duration or not duration_unit:
            return False

        duration_map = {'day': 'days', 'week': 'weeks', 'month': 'months'}
        duration_key = duration_map.get(duration_unit)
        if not duration_key:
            return False

        duration_value = max(duration, 0)
        duration_delta = relativedelta(**{duration_key: duration_value})
        if duration_value:
            duration_delta -= relativedelta(days=1)
        return self.start_date + duration_delta

    def _get_active_fitness_package_conflict(self):
        self.ensure_one()
        if self.division != 'fitness' or not self.partner_id:
            return self.env['service.package']
        return self.sudo().search([
            ('id', '!=', self.id),
            ('partner_id', '=', self.partner_id.id),
            ('division', '=', 'fitness'),
            ('state', 'in', ['valid', 'extended']),
            ('qty', '>', 0),
            '|',
            ('extended_date', '>=', fields.Date.context_today(self)),
            ('expiry_date', '>=', fields.Date.context_today(self)),
        ], limit=1)

    def action_validate(self):
        self.ensure_one()
        active_package = self._get_active_fitness_package_conflict()
        if active_package:
            raise UserError(_(
                'Cannot start this fitness package while another fitness package is active: %s'
            ) % active_package.display_name)

        if not self.start_date:
            self.start_date = fields.Date.context_today(self)

        expiry_date = self._calculate_expiry_date_from_start()
        if expiry_date:
            self.expiry_date = expiry_date

        self.write({'state': 'valid'})

        self._update_combo_package_dates()

    @api.model
    def _refresh_missing_expiry_dates(self):
        packages = self.search([
            ('start_date', '!=', False),
            ('expiry_date', '=', False),
            ('state', 'in', ['valid', 'extended']),
        ])
        for package in packages:
            expiry_date = package._calculate_expiry_date_from_start()
            if expiry_date:
                package.expiry_date = expiry_date
        return True

    def _reset_fitness_dates_if_no_used_usage(self):
        for package in self.filtered(lambda r: r.division == 'fitness'):
            used_usage_count = self.env['package.usage'].sudo().search_count([
                ('service_package_id', '=', package.id),
                ('state', '=', 'used'),
            ])
            if used_usage_count:
                continue
            package.write({
                'start_date': False,
                'expiry_date': False,
                'additional_days': 0,
                'state': 'new',
            })
            if hasattr(package, 'penalty_day'):
                package.penalty_day = 0
            package.message_post(body=_('Package reset to New: no remaining used deductions after cancellation.'))

    def _get_effective_expiry_date(self):
        self.ensure_one()
        return self.extended_date or self.expiry_date

    @api.model
    def cron_auto_kick_start_fitness_packages(self):
        """Start the oldest new fitness package after one month without active coverage."""
        today = fields.Date.context_today(self)

        candidate_domain = [
            ('partner_id', '!=', False),
            ('division', '=', 'fitness'),
            ('state', '=', 'new'),
            ('qty', '>', 0),
            ('purchase_date', '!=', False),
        ]
        partner_ids = self.env.context.get('am_auto_kick_start_partner_ids')
        if partner_ids:
            candidate_domain.append(('partner_id', 'in', partner_ids))
        candidates = self.search(candidate_domain, order='purchase_date asc, id asc')
        candidate_partner_ids = candidates.mapped('partner_id').ids
        if not candidate_partner_ids:
            return 0

        active_partner_ids = set(self.search([
            ('partner_id', 'in', candidate_partner_ids),
            ('division', '=', 'fitness'),
            ('state', 'in', ['valid', 'extended']),
            ('qty', '>', 0),
            '|',
            ('extended_date', '>=', today),
            ('expiry_date', '>=', today),
        ]).mapped('partner_id').ids)

        latest_coverage_by_partner = {}
        coverage_packages = self.search([
            ('partner_id', 'in', candidate_partner_ids),
            ('division', '=', 'fitness'),
            ('state', 'not in', ['new', 'cancelled']),
            '|',
            ('expiry_date', '!=', False),
            ('extended_date', '!=', False),
        ])
        for package in coverage_packages:
            expiry_date = package._get_effective_expiry_date()
            if not expiry_date:
                continue
            partner_id = package.partner_id.id
            current_expiry_date = latest_coverage_by_partner.get(partner_id)
            if not current_expiry_date or expiry_date > current_expiry_date:
                latest_coverage_by_partner[partner_id] = expiry_date

        started_count = 0
        processed_partner_ids = set()
        for package in candidates:
            partner = package.partner_id
            if partner.id in processed_partner_ids:
                continue
            processed_partner_ids.add(partner.id)

            if partner.id in active_partner_ids:
                continue

            reference_date = latest_coverage_by_partner.get(partner.id) or package.purchase_date
            if not reference_date or reference_date + relativedelta(months=1) > today:
                continue

            package.action_validate()
            package.message_post(body=_(
                'Package auto-started because the member had no active fitness package for 1 month.'
            ))
            started_count += 1

        return started_count

    def action_view_booking(self):
        self.ensure_one()
        service_booking_ids = self.booked_line_ids
        record_ids = service_booking_ids.mapped('booking_id')
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Bookings',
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

    def update_remaining_qty(self):
        """
        Deprecated ? does not seem to be used ? or is it used by API call ?
        TO BE REMOVED ?
        """
        for rec in self:
            service_booking_ids = self.booked_activity_ids
            used_qty = len(service_booking_ids.filtered(lambda r: r.booking_id.state == 'checked'))
            rec.qty = rec.purchased_qty - used_qty

    def button_reservation(self):
        """
        Open wizard to create and immediately reserve a new reservation line.
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'New Reservation',
            'res_model': 'wiz.service.package.reservation',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_package_id': self.id},
        }

    def button_filter_enhanced(self):
        """
        On a service package, return the list of parent / sub package.
        This method is supposed to be called from the list view of service packages of a single member. (from the
        contact form)
        """
        self.ensure_one()
        if not self.parent_package_id and not self.sub_package_id:
            raise UserError(_('This package is not a parent or sub package.'))

        record_ids = self | self.sub_package_id | self.parent_package_id
        action = {
            'type': 'ir.actions.act_window',
            'name': f'Enhanced Package',
            'view_mode': 'form',
            'res_model': 'service.package',
            'views': [
                (self.env.ref('am_operation.service_package_view_tree2').id, 'tree'),
                (False, 'form')
            ],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action

    def _calculate_available_qty(self):
        """
        Return the remaining quantity in the package. By default, it is the field qty. However, this method is meant
        to be overridden by the child class, for example, the module am_sale_payment would add a limit related to the
        payment if it is an in-house installment plan.
        """
        self.ensure_one()
        remaining_qty = self.qty
        return remaining_qty

    def adjust_qty(self, qty):
        """
        Check if there is sufficient remaining quantity in the package
        if qty < 0: it is a usage (deduction)
        if qty > 0: it is a refund (top up)
        """
        self.ensure_one()
        available_qty = self._calculate_available_qty()
        if qty < 0 and available_qty < -qty:
            raise UserError('Insufficient amount in the package')

        self.qty += qty
        if self.state == 'new':
            self.action_validate()

        # company_id = self.env.user.company_id
        # adjusted to env company cause user might handle multiple branches
        company_id = self.env.company
        amount_to_amortize = self.purchased_qty and round(self.tendered_amount / self.purchased_qty, 2) * qty or 0

        if amount_to_amortize and self.qty > 0:
            if qty < 0: # usage
                if self.unamortized_amount >= -amount_to_amortize:
                    company_id.journal_entry_adj_package(self, amount_to_amortize, note='Usage - Service Package')
                    self.unamortized_amount += amount_to_amortize
            else: # refund
                company_id.journal_entry_adj_package(self, amount_to_amortize, note='Cancel/Refund - Service Package')
                self.unamortized_amount += amount_to_amortize
        
        elif not amount_to_amortize:
            if self.qty <= 0:
                self.write({'state': 'done', 'unamortized_amount': 0})            

        else: # self.qty <= 0:
            company_id.journal_entry_adj_package(self, self.unamortized_amount)
            self.write({'state': 'done', 'unamortized_amount': 0})

        # In case the end qty is > 0 make sure the package state is set to valid
        if self.qty > 0:
            self.state = 'valid'

    def _get_amortized_amount(self, qty):
        """
        Compute the amount to be amortized from the service package.
        """
        self.ensure_one()
        original_qty = self.purchased_qty
        tendered_amount = self.tendered_amount
        amount = tendered_amount and round(qty / tendered_amount * original_qty, 2) or 0.0
        return amount

    def compute_expiry_date(self):
        """
        Return the expiry date, considering the extended date if any.
        """
        self.ensure_one()
        expiry_date = self.extended_date and max(self.expiry_date, self.extended_date) or self.expiry_date
        return expiry_date

    def button_extend_expiry(self):
        """Update the extended date. It must be after the expiry date."""
        self.ensure_one()

        if self.division != 'wellness':
            raise UserError('Only wellness service packages can be extended via this wizard.')

        if self.state not in ['new', 'valid', 'expired']:
            raise UserError('The package must be in New, Valid or Expired state to be extended')

        expiry_date = self.compute_expiry_date()

        vals = {'service_package_id': self.id,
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

    def _update_combo_package_dates(self):
        for record in self:
            if record.combo_package_id and record.state == 'valid':
                combo = record.combo_package_id

                if not combo.start_date:
                    combo.write({
                        'start_date': record.start_date,
                    })

    def button_refund(self):
        self.ensure_one()
        if self.refunded:
            raise UserError(_('This package is already refunded.'))
        self.write({
            'refunded': True,
            'status_before_refund': self.state,
            'state': 'done',
            'refund_date': fields.Date.context_today(self),
            'refund_qty': self.qty,
            'qty': 0,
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
            'qty': self.refund_qty,
            'refund_qty': 0,
        })

    def action_expire(self):
        """
        Expire the package. The unamortized amount is moved to expired amount.
        """
        self.ensure_one()
        if self.state not in ['new', 'valid']:
            raise UserError('Only packages in New or Valid status can be expired')
        if not self.start_date or not self.expiry_date:
            raise UserError('Cannot expire a package that has not started')

        self.write({'state': 'expired'})
        if self.unamortized_amount > 0:
            company_id = self.env.user.company_id
            company_id.journal_entry_adj_package(self, -self.unamortized_amount, note='Expiry')
            self.expired_amount += self.unamortized_amount
            self.unamortized_amount = 0


    def action_cancel_expiry(self):
        """
        Cancel the expiry of the package. The expired amount is moved back to unamortized amount.
        """
        self.ensure_one()
        if self.state != 'expired':
            raise UserError('Only packages in Expired status can be uncancelled')

        today = fields.Date.today()
        if today > self.expiry_date:
            raise UserError('Unauthorised Operation\nExtend the package instead of uncancelling it')

        self.write({'state': 'valid'})
        if self.expired_amount > 0:
            self.unamortized_amount += self.expired_amount
            self.expired_amount = 0

            company_id = self.env.user.company_id
            company_id.journal_entry_adj_package(self, self.unamortized_amount, note='Cancel Expiry')


    def extend_package(self, extended_date, note=''):
        """
        Extend the package to the extended date
        """
        self.ensure_one()
        if not extended_date:
            raise UserError('Please enter extended date')
        if self.not_extendable:
            raise UserError(f'Package "{self.display_name}" cannot be extended: the product is marked as not extendable.')
        if self.product_id.is_trial:
            raise UserError(f'Package "{self.display_name}" cannot be extended: trial packages are not extendable.')

        current_extended_date = self.extended_date or self.expiry_date or False

        # We use additional_days and penalty_days to compute the extended date. So when extending, we need to adjust
        # additional_days. We cannot simply set the new extended_date
        if current_extended_date:
            additional_days = self.additional_days + (extended_date - current_extended_date).days
        else:
            raise UserError('The package has no expiry date or extended date to extend from')

        self.additional_days = additional_days

        # if self.extended_date:
        #     additional_days = (extended_date - self.extended_date).days
        #     self.additional_days = additional_days
        # elif self.expiry_date:
        #     additional_days = (extended_date - self.expiry_date).days
        #     self.additional_days = additional_days
        # else:
        #     raise UserError('The package has no expiry date to extend from')

        if extended_date >= fields.Date.today():
            self.state = 'extended'
        else:
            self.state = 'expired'

        if note:
            self.message_post(body=note)

        extension_id = self.env['service.package.extension'].create({
            'service_package_id': self.id,
            'extension_date': fields.Date.today(),
            'old_date': current_extended_date,
            'new_date': extended_date,
            'reason': note or ''
        })
        return extension_id

    @api.model
    def cron_update_state(self):
        """
        Scheduled action to update service package states based on expiry and extended dates.
        This method should be called by a scheduled action to automatically expire packages.
        """
        current_date = fields.Date.today()
        
        # Find all packages where qty <= 0 and state is not 'done' or 'expired'
        # Update their state to 'done'
        zero_qty_packages = self.search([
            ('qty', '<=', 0),
            ('state', 'not in', ['done', 'cancelled','extended','converted'])
        ])
        if zero_qty_packages:
            try:
                zero_qty_packages.write({'state': 'done'})
                _logger.info(
                    "Zero-quantity package cleanup completed (%d)",
                    len(zero_qty_packages),
                )
            except Exception as e:
                _logger.error(
                    "Zero-quantity package cleanup failed (%s)",
                    type(e).__name__,
                )


        # Find all valid packages where expiry_date has passed and call action_expire()
        expired_packages = self.search([
            ('qty', '>', 0),
            ('state', '!=', 'expired'),
            ('expiry_date', '<', current_date),
            ('extended_date', '<', current_date),
        ])
        
        for package in expired_packages:
            try:
                package.action_expire()
                _logger.info("Package expiry cron updated a package")
            except Exception as e:
                _logger.error("Package expiry cron failed (%s)", type(e).__name__)
        
        # Find all packages where extended_date has passed and state is not 'expired'
        # Update their state directly to 'expired'
        extended_expired_packages = self.search([
            ('qty', '>', 0),
            ('extended_date', '>=', current_date),
            ('expiry_date', '<', current_date),
            ('state', '!=', 'extended')
        ])
        
        if extended_expired_packages:
            try:
                extended_expired_packages.write({'state': 'extended'})
                _logger.info(
                    "Extended-package cleanup completed (%d)",
                    len(extended_expired_packages),
                )
            except Exception as e:
                _logger.error(
                    "Extended-package cleanup failed (%s)",
                    type(e).__name__,
                )
        
        
        
        return True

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


class ServicePackageReservation(models.Model):
    _name = 'service.package.reservation'
    _description = 'Service package reservations'

    package_id = fields.Many2one('service.package', 'Service package', ondelete='cascade')
    name = fields.Char('Note', states={'reserved': [('readonly', True)], 'expired': [('readonly', True)]}, readonly=False)
    qty = fields.Integer('Qty', default=1, readonly=False, states={'reserved': [('readonly', True)], 'expired': [('readonly', True)]})
    booking_ref = fields.Char('Booking Ref')
    expired_package_usage_id = fields.Many2one('package.usage', 'Expired Usage', readonly=True)
    state = fields.Selection([
        ('new', 'New'),
        ('reserved', 'Reserved'),
        ('unreserved', 'Cancelled'),
        ('expired', 'Expired'),
    ], string='Status', required=True, default='new', readonly=True)

    def unlink(self):
        blocked = self.filtered(lambda r: r.state in ('reserved', 'expired'))
        if blocked:
            raise UserError(_('You cannot delete a reserved or expired reservation.'))
        return super(ServicePackageReservation, self).unlink()

    def write(self, vals):
        for rec in self:
            if rec.state == 'expired':
                raise UserError(_('An expired reservation cannot be modified.'))
        return super(ServicePackageReservation, self).write(vals)

    def button_expire(self):
        self.ensure_one()
        self._do_unreserve(reason='Reservation expired')
        usage = self.env['package.usage'].create({
            'partner_id': self.package_id.partner_id.id,
            'service_package_id': self.package_id.id,
            'package_type': 'service',
            'qty': 1,
            'start_datetime': fields.Datetime.now(),
            'note': f'Reservation expired. {self.name}',
        })
        usage.button_confirm()
        # bypass write() guard: state is currently 'unreserved', safe to set expired
        super(ServicePackageReservation, self).write({
            'state': 'expired',
            'expired_package_usage_id': usage.id,
        })

    def cancel_expire(self):
        self.ensure_one()
        if self.state != 'expired':
            raise UserError(_('Only expired reservations can be un-expired.'))
        if self.expired_package_usage_id:
            self.expired_package_usage_id.button_cancel()  # qty += 1
        # Restore reservation: bypass write() guard, set back to reserved and re-hold qty
        super(ServicePackageReservation, self).write({
            'state': 'reserved',
            'expired_package_usage_id': False,
        })
        self.package_id.qty -= self.qty  # qty -= 1
        self.package_id.message_post(body=f'Reservation expiry cancelled: {self.name}')

    def button_reserve(self):
        self.ensure_one()
        if self.state ==  'reserved':
            return
        self.state = 'reserved'
        self.package_id.qty += - self.qty
        if self.package_id.qty < 0:
            raise UserError('Insufficient quantity in the package')

    def _do_unreserve(self, reason=''):
        """Internal unreserve logic, called by the wizard and by button_expire()."""
        self.ensure_one()
        if self.state != 'reserved':
            return
        self.state = 'unreserved'
        self.package_id.qty += self.qty
        body = f'Reservation unreserved: {self.name}'
        if reason:
            body += f' — Reason: {reason}'
        self.package_id.message_post(body=body)

    def button_unreserve(self):
        self.ensure_one()
        if self.state != 'reserved':
            return
        return {
            'type': 'ir.actions.act_window',
            'name': 'Unreserve',
            'res_model': 'wiz.unreserve.reservation',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_reservation_id': self.id},
        }
