from odoo import api, fields, models
from odoo.api import SUPERUSER_ID
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)

SGTZ = 8
EXPIRY_WARNING_DAYS = 30


def _get_booking_date_for_package_validation(start_datetime):
    """Return the booking date in Singapore time for package validity checks."""
    if not start_datetime:
        return fields.Date.today()
    return (start_datetime + timedelta(hours=SGTZ)).date()


class ClassBooking(models.Model):
    _name = 'class.booking'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Class Booking'

    @api.model
    def _can_user_front_desk_class_booking(self, user=None):
        """Front desk (customer service) and above — Show Up / check-in desk actions."""
        user = user or self.env.user
        if not user:
            return False
        if user.id == SUPERUSER_ID or user.has_group('base.group_system'):
            return True
        return (
            user.has_group('am_master.group_customer_service')
            or user.has_group('am_master.group_supervisor')
            or user.has_group('am_master.group_spa_mship_manager')
            or user.has_group('am_master.group_branch_manager')
            or user.has_group('am_master.group_area_manager')
            or user.has_group('am_master.group_admin')
        )

    @api.model
    def _can_user_forfeit_no_show(self, user=None):
        """Branch manager and above — NO SHOW (forfeited)."""
        user = user or self.env.user
        if not user:
            return False
        if user.id == SUPERUSER_ID:
            return True
        return (
            user.has_group('base.group_system')
            or user.has_group('am_master.group_branch_manager')
            or user.has_group('am_master.group_area_manager')
            or user.has_group('am_master.group_admin')
        )

    @api.model
    def _can_user_remove_booking(self, user=None):
        """Branch manager and above — permanently remove class bookings."""
        user = user or self.env.user
        if not user:
            return False
        if user.id == SUPERUSER_ID:
            return True
        return (
            user.has_group('base.group_system')
            or user.has_group('am_master.group_branch_manager')
            or user.has_group('am_master.group_area_manager')
            or user.has_group('am_master.group_admin')
        )

    def _with_user_company_access(self):
        """Temporarily extend company context to the user's assigned branches."""
        user_company_ids = set(self.env.user.company_ids.ids)
        context_company_ids = set(
            self.env.context.get('allowed_company_ids') or self.env.companies.ids
        )
        booking_company_ids = set(self.sudo().mapped('company_id').ids)
        extra_company_ids = booking_company_ids & user_company_ids
        if not extra_company_ids or extra_company_ids.issubset(context_company_ids):
            return self
        return self.with_context(
            allowed_company_ids=sorted(context_company_ids | extra_company_ids)
        )

    partner_id = fields.Many2one('res.partner', string='Member', required=True, tracking=True)
    membership = fields.Char(string="Membership", related="partner_id.membership")
    index = fields.Integer('Waiting No.', store=True, compute="_compute_index")
    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', tracking=True, ondelete='restrict')
    checkin_time = fields.Datetime('Check-in Time')
    member_check_in_time = fields.Datetime('Member Check-in Time', tracking=True)
    # check_in_by = fields.Many2one('res.users', string='Checked in by', tracking=True)
    check_in_by = fields.Char(string='Checked-in by')
    forfeited_by = fields.Char(string='Forfeited by', tracking=True)
    check_in_status = fields.Selection([('check_in', 'Checked In'),('waiting_list', 'Waiting List'),
                              ('no_show', 'No Show')], string='Check In Status', compute="compute_check_in_status", store=True)
    # Note: in the states: ['booked', 'show_up', 'waiting_list'], the service package qty is pending for deduction
    # in the states: ['attended', 'forfeited'], the service package qty is deducted
    # in the states: ['trainer_cancelled', 'cancelled'], the service package qty is not deducted, and won't be.
    state = fields.Selection([('booked', 'Booked'), ('show_up', 'Show up'), ('waiting_list', 'Waiting List'),
                              ('attended', 'Attended'), ('cancelled', 'Cancelled'), ('trainer_cancelled', 'Trainer Cancelled'),
                              ('forfeited', 'No Show')], string='Status', default='booked', tracking=True)

    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    class_start_datetime = fields.Datetime(related='class_schedule_id.start_datetime', string='Date & Time', store=True, readonly=True)
    class_end_datetime = fields.Datetime(related='class_schedule_id.end_datetime', string='End Date & Time', store=True, readonly=True)
    partner_image = fields.Binary(related='partner_id.image_1920', string='Member Image', store=True, readonly=True)
    service_package_id = fields.Many2one('service.package', 'Service Package', tracking=True)
    package_expiry_date = fields.Date('Package Expiry Date', related='service_package_id.expiry_date', store=True, readonly=True)
    expiry_warning = fields.Boolean('Expiry Warning', compute='_compute_expiry_warning', store=True, readonly=True,
                                    help='Flag to indicate if the package is expiring within 30 days')

    user_id = fields.Many2one('res.users', string='Reserved by')
    spot = fields.Integer('Spot')
    package_usage_id = fields.Many2one('package.usage', 'Package Usage')
    from_mobile_app = fields.Boolean(string="Mobile Apps", default=False)
    # Technical fields for UI

    schedule_domain = fields.Binary('Domain', compute='_compute_schedule_domain')

    index_spot = fields.Char(string="Index / Spot", compute="_compute_index_spot")
    instructor_name = fields.Char(string='Instructor Name', related='class_schedule_id.instructor_name')
    show_transfer_button = fields.Boolean(
        string='Show Transfer',
        compute='_compute_show_transfer_button',
        help='True when this row is #1 on the waiting list and the class still has capacity.',
    )


    def _compute_index_spot(self):
        for rec in self:
            rec.index_spot = rec.index if rec.state == 'waiting_list' else rec.spot

    @api.depends('state', 'index', 'class_schedule_id.available', 'class_schedule_id.booking_ids.state')
    def _compute_show_transfer_button(self):
        for rec in self:
            rec.show_transfer_button = bool(
                rec.state == 'waiting_list'
                and rec.index == 1
                and rec.class_schedule_id
                and rec.class_schedule_id.available > 0
            )

    @api.depends('state')
    def compute_check_in_status(self):
        for rec in self:
            if rec.state == 'waiting_list':
                rec.check_in_status = 'waiting_list'
                continue
            elif rec.checkin_time:
                rec.check_in_status = 'check_in'
                continue
            else:
                rec.check_in_status = 'no_show'
                continue

    @api.depends('class_schedule_id', 'state')
    def _compute_index(self):
        """Compute sequential waiting list number per class schedule."""

        for schedule in self.mapped('class_schedule_id'):

            waiting = self.search([
                ('class_schedule_id', '=', schedule.id),
                ('state', '=', 'waiting_list')
            ], order="create_date ASC, id ASC")

            for idx, rec in enumerate(waiting, start=1):
                rec.index = idx

        # For records not in waiting_list, clear index
        for rec in self.filtered(lambda r: r.state != 'waiting_list'):
            rec.index = 0

    def _compute_schedule_domain(self):
        now = fields.Datetime.now()
        for record in self:
            available_schedule_ids = self.env['class.schedule'].search([
                ('start_datetime', '>=', now),
                ('start_datetime', '<=', now + timedelta(days=14))
            ])
            record.schedule_domain = available_schedule_ids and [('id', 'in', available_schedule_ids.ids)] or []

    @api.depends('package_expiry_date', 'class_start_datetime')
    def _compute_expiry_warning(self):
        for record in self:
            if not record.package_expiry_date or not record.class_start_datetime:
                record.expiry_warning = False
                continue
            difference = record.package_expiry_date - record.class_start_datetime.date()
            record.expiry_warning = difference.days <= EXPIRY_WARNING_DAYS

    @api.model
    def _get_max_active_bookings_limit(self):
        """
        Global maximum active bookings limit per member, stored in ir.config_parameter.

        This value is shared across all companies and is not company-specific.
        """
        param_key = 'am_fitness.max_active_bookings'
        default_limit = 10
        icp = self.env['ir.config_parameter'].sudo()
        value = icp.get_param(param_key)
        try:
            return int(value) if value is not None else default_limit
        except (TypeError, ValueError):
            return default_limit

    @api.model
    def count_active_bookings(self, partner_id, company_id=None):
        """
        Count active bookings for a partner (excluding waiting_list state).

        Active states: ['booked', 'show_up', 'attended', 'forfeited'].
        This count is global across all companies and intentionally does
        NOT filter on company.

        :param partner_id: res.partner record
        :param company_id: kept for backward compatibility (ignored)
        :return: int - count of active bookings
        """
        now = fields.Datetime.now()
        domain = [
            ('partner_id', '=', partner_id.id),
            ('state', 'in', ['booked', 'show_up', 'attended', 'forfeited']),
            ('class_start_datetime', '>=', now),
        ]

        return self.sudo().search_count(domain)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            class_schedule = vals.get('class_schedule_id', False)
            if not class_schedule:
                continue

            partner = vals.get('partner_id', False)
            if not partner:
                raise UserError('Partner is required to book a class')

            partner_id = self.env['res.partner'].browse(partner)
            class_schedule_id = self.env['class.schedule'].browse(class_schedule)

            if partner_id and not partner_id.with_company(class_schedule_id.company_id).check_member_availability(
                class_schedule_id.start_datetime,
                class_schedule_id.end_datetime,
                exclude_model='class.booking',
                exclude_id=False,
            ):
                conflict_message = partner_id._get_member_activity_conflict_message(
                    class_schedule_id.start_datetime,
                    class_schedule_id.end_datetime,
                    exclude_model='class.booking',
                    exclude_id=False,
                    target_company=class_schedule_id.company_id,
                )
                raise UserError(conflict_message or 'Member is not available during the selected class time window')

            booking_date = _get_booking_date_for_package_validation(class_schedule_id.start_datetime)
            if not partner_id.has_valid_gym_package(
                booking_date=booking_date,
                peak_periods=class_schedule_id.class_period_type == 'normal',
                company_id=class_schedule_id.company_id.id,
                include_waiting_list=True,
            ):
                suspension_message = partner_id._get_fitness_suspension_booking_block_message(booking_date)
                if suspension_message:
                    raise UserError(suspension_message)
                raise UserError('No valid package found for this member.')
            ct = self.count_overlapping_booking(partner_id, class_schedule_id)
            if ct > 0:
                conflict_message = partner_id._get_member_activity_conflict_message(
                    class_schedule_id.start_datetime,
                    class_schedule_id.end_datetime,
                    exclude_model='class.booking',
                    exclude_id=False,
                    target_company=class_schedule_id.company_id,
                )
                raise UserError(conflict_message or 'There is an overlapping booking for this class schedule')

            max_active_bookings = self._get_max_active_bookings_limit()
            active_count = self.count_active_bookings(partner_id)

            if active_count >= max_active_bookings:
                raise UserError(
                    f'Member cannot have more than {max_active_bookings} active class bookings. '
                )

            if class_schedule_id.available <= 0:
                vals['state'] = 'waiting_list'
                vals['check_in_status'] = 'waiting_list'
            elif not vals.get('from_mobile_app'):
                # Staff UI: stale wizard can still send waiting_list while class has capacity.
                # Mobile/API (from_mobile_app) keeps controller logic (booking_limit + available).
                effective_state = vals.get('state', 'booked')
                if effective_state == 'waiting_list' and class_schedule_id.available > 0:
                    vals['state'] = 'booked'
                    vals.pop('check_in_status', None)

        return super(ClassBooking, self).create(vals_list)

    def write(self, vals):
        wait_list = []
        if 'state' in vals or 'partner_id' in vals or 'class_schedule_id' in vals:
            class_schedule = vals.get('class_schedule_id', False)

            for rec in self:
                state = vals.get('state') or rec.state
                class_schedule_id = class_schedule and self.env['class.schedule'].browse(class_schedule) or rec.class_schedule_id
                if state in ['booked', 'waiting_list']:
                    partner = vals.get('partner_id', False)
                    partner_id = partner and self.env['res.partner'].browse(partner) or rec.partner_id

                    if not class_schedule_id or not partner_id:
                        raise UserError('Class schedule and partner are mandatory values')

                    booking_date = _get_booking_date_for_package_validation(class_schedule_id.start_datetime)
                    if not partner_id.has_valid_gym_package(
                        booking_date=booking_date,
                        peak_periods=class_schedule_id.class_period_type == 'normal',
                        company_id=class_schedule_id.company_id.id,
                        include_waiting_list=True,
                    ):
                        suspension_message = partner_id._get_fitness_suspension_booking_block_message(booking_date)
                        if suspension_message:
                            raise UserError(suspension_message)
                        raise UserError('No valid package found for this member.')

                    # Check active booking limit for state changes (global across companies)
                    max_active_bookings = self._get_max_active_bookings_limit()
                    
                    # Check if this change would increase the active booking count
                    old_state = rec.state
                    new_state = vals.get('state', old_state)
                    
                    # Count active bookings excluding current record (global across companies)
                    active_count = self.count_active_bookings(partner_id)
                    
                    # If current record is active, subtract 1 from count
                    if old_state in ['booked', 'show_up', 'attended', 'forfeited']:
                        active_count -= 1
                    
                    # If new state is active, add 1 to count
                    if new_state in ['booked', 'show_up', 'attended', 'forfeited']:
                        active_count += 1
                    
                    # Check limit if we're moving to an active state OR if member is at limit and trying to change to waiting_list
                    if (new_state in ['booked', 'show_up', 'attended', 'forfeited'] and active_count > max_active_bookings) or \
                       (active_count >= max_active_bookings and new_state == 'waiting_list'):
                        raise UserError(
                            f'Member cannot have more than {max_active_bookings} active class bookings. '
                            f'Current active bookings: {active_count}. '
                            'Waiting list bookings are not counted toward this limit, but members at the limit cannot book new waiting list bookings either. '
                            'Please cancel or modify existing bookings first.'
                        )

                    # Automatically set to waiting_list if the class is fully booked
                    if class_schedule_id.available <= 0:
                        wait_list.append(rec.id)

                    ct = self.count_overlapping_booking(partner_id, class_schedule_id)
                    if rec.state in ['booked', 'waiting_list']:
                        overlapping = ct > 1
                    else:
                        overlapping = ct > 0

                    if overlapping:
                        conflict_message = partner_id._get_member_activity_conflict_message(
                            class_schedule_id.start_datetime,
                            class_schedule_id.end_datetime,
                            exclude_model='class.booking',
                            exclude_id=rec.id,
                            target_company=class_schedule_id.company_id,
                        )
                        raise UserError(conflict_message or 'There is an overlapping booking for this class schedule')

                    # Cross-module: ensure member availability window is free (e.g., PT bookings)
                    if partner_id and not partner_id.with_company(class_schedule_id.company_id).check_member_availability(
                        class_schedule_id.start_datetime,
                        class_schedule_id.end_datetime,
                        exclude_model='class.booking',
                        exclude_id=rec.id,
                    ):
                        conflict_message = partner_id._get_member_activity_conflict_message(
                            class_schedule_id.start_datetime,
                            class_schedule_id.end_datetime,
                            exclude_model='class.booking',
                            exclude_id=rec.id,
                            target_company=class_schedule_id.company_id,
                        )
                        raise UserError(conflict_message or 'Member is not available during the selected class time window')

        if wait_list:
            wait_list_ids = self.env['class.booking'].browse(wait_list)
            wait_list_vals = vals.copy()
            wait_list_vals['state'] = 'waiting_list'
            if len(wait_list_ids) < len(self):
                super(ClassBooking, wait_list_ids).write(wait_list_vals)
                return super(ClassBooking, self - wait_list_ids).write(vals)
            else:
                return super(ClassBooking, self).write(wait_list_vals)

        else:
            return super(ClassBooking, self).write(vals)


    @api.model
    def count_overlapping_booking(self, partner_id, class_schedule_id):
        """
        Verify that there is no overlapping booking (state in ['booked', 'waiting_list']) for the given partner_id
        :param partner_id: res.partner
        :param class_schedule_id: class.schedule
        """

        # Overlapping
        start_datetime = class_schedule_id.start_datetime
        end_datetime = class_schedule_id.end_datetime

        domain = [
            ('partner_id', '=', partner_id.id),
            ('state', 'in', ['booked', 'waiting_list']),
            ('class_start_datetime', '<', end_datetime),
            ('class_end_datetime', '>', start_datetime)]

        overlapping_booking_count = self.sudo().search_count(domain)
        return overlapping_booking_count

    def button_set_show_up(self):
        """
        Set the booking to 'show_up' after company staff authentication
        :return:
        """
        self.ensure_one()
        if self.state != 'booked':
            raise UserError('You can only set a booking to show up if it is booked')

        # Member kiosk: only when called with sudo() + context (see am_fitness_kiosk process_checkin).
        if self.env.context.get('fitness_kiosk_member_checkin') and getattr(self.env, 'su', False):
            return self._mark_member_show_up(
                check_in_by=self.env.context.get('fitness_kiosk_check_in_by') or 'Member Kiosk'
            )

        if not self._can_user_front_desk_class_booking():
            raise AccessError(
                'Only front desk staff and above may mark a booking as Show Up.'
            )

        schedule = self.class_schedule_id

        view = self.env.ref('am_fitness.view_wiz_company_booking_show_authenticate')
        ctx = {
            'default_class_schedule_id': schedule.id,
            'set_show_up_booking_id': self.id,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Staff Authentication',
            'res_model': 'wiz.company.booking.show.authenticate',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': ctx,
        }

    def _mark_member_show_up(self, check_in_by, checkin_time=False):
        self.ensure_one()
        checkin_time = checkin_time or fields.Datetime.now()
        self.write({
            'member_check_in_time': checkin_time,
            'check_in_by': check_in_by,
        })
        if self.class_schedule_id.state == 'completed':
            return self.set_attended(allow_from_booked=True)
        self.state = 'show_up'
        return True

    def button_set_attended(self):
        """
        Set the booking to 'attended'
        :return:
        """
        self.ensure_one()
        if self.state != 'show_up':
            raise UserError('You can only set a booking to attended if it is show up')
        return self.set_attended()

    def button_set_cancelled(self):
        """
        Set the booking to 'cancelled' with optional package extension
        :return:
        """
        self = self._with_user_company_access()
        self.ensure_one()
        if self.state not in ['booked', 'waiting_list', 'show_up', 'attended']:
            raise UserError('You can only cancel bookings that are booked, waiting list, show up, or attended')
        
        # If attended, ask about package extension
        if self.state == 'attended' and self.service_package_id:
            if self.package_usage_id:
                domain = [('id', '!=', self.id),
                          ('package_usage_id', '=', self.package_usage_id.id),
                          ('state', 'in', ['attended'])]
                other_booking_count = self.env['class.booking'].search_count(domain)
                if other_booking_count == 0:
                    self.package_usage_id.button_cancel()
                    self.package_usage_id = False
            self.state = 'cancelled'
            '''
             Temporarily disable extension for class.booking directly (25/09/2025 meeting)
            '''
            # view = self.env.ref('am_fitness.view_wiz_cancel_booking_with_extension')
            # ctx = {
            #     'default_class_booking_id': self.id,
            #     'default_partner_id': self.partner_id.id,
            #     'default_service_package_id': self.service_package_id.id,
            #     'default_extend_package': True,  # Default to extend for attended bookings
            # }
            # return {
            #     'type': 'ir.actions.act_window',
            #     'name': 'Cancel Booking with Package Extension',
            #     'res_model': 'wiz.cancel.booking.with.extension',
            #     'view_mode': 'form',
            #     'views': [(view.id, 'form')],
            #     'view_id': view.id,
            #     'target': 'new',
            #     'context': ctx,
            # }
        else:
            # For non-attended bookings, just cancel without extension
            self.state = 'cancelled'

            # Log booking cancellation time in chatter (covers fitness class & PT bookings)
            cancel_time = fields.Datetime.now()
            user_name = self.env.user.display_name or self.env.user.name
            msg = "Booking cancelled at %s by %s." % (
                fields.Datetime.to_string(cancel_time),
                user_name,
            )
            self.message_post(body=msg)

            self.class_schedule_id.next_waiting_list(from_mobile_app=self.from_mobile_app)

            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }

    def action_transfer_from_waiting_list(self):
        """Promote this waiting list booking to booked when it is first in queue and class has capacity."""
        self.ensure_one()
        if not self.env.user.has_group('am_master.group_branch_manager'):
            raise AccessError(
                'Only branch managers may transfer a waiting list booking to booked.'
            )
        if self.state != 'waiting_list':
            raise UserError('Only waiting list bookings can be transferred.')
        schedule = self.class_schedule_id
        if not schedule:
            raise UserError('Class schedule is required.')
        if schedule.available <= 0:
            raise UserError('The class is full; cannot transfer from the waiting list.')
        waiting = schedule.booking_ids.filtered(lambda r: r.state == 'waiting_list')
        first = waiting.sorted(key=lambda r: (r.create_date, r.id))[:1]
        if not first or first.id != self.id:
            raise UserError(
                'Only the first waiting list booking (by booking time) can be transferred.'
            )
        self.write({'state': 'booked'})
        self.message_post(
            body='Transferred from waiting list to booked by %s.'
            % (self.env.user.display_name or self.env.user.name,)
        )
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _set_service_package(self):
        """
        Set the service package for the booking
        :return:
        """
        self.ensure_one()
        if self.service_package_id:
            return

        if not self.partner_id:
            raise UserError('Partner is required to set the service package')
        res = self.partner_id.get_single_gym_package(
            booking_date=_get_booking_date_for_package_validation(self.class_start_datetime),
            peak_periods=self.class_schedule_id.class_period_type == 'normal',
            company_id=self.company_id.id,
        )
        package = res.get('id', False)
        if not package:
            return
        self.write({'service_package_id': package})

    def _validate_service_package_for_booking(self):
        self.ensure_one()
        service_package = self.service_package_id
        if not service_package:
            raise UserError('No eligible fitness package found for this booking.')

        booking_date = _get_booking_date_for_package_validation(self.class_start_datetime)
        if service_package.state not in ['new', 'valid', 'extended']:
            raise UserError('The selected fitness package is not active.')
        if service_package.state == 'new':
            active_package = service_package._get_active_fitness_package_conflict()
            if active_package:
                raise UserError(
                    'Cannot use this fitness package while another fitness package is active: %s'
                    % active_package.display_name
                )
        if service_package.qty <= 0:
            raise UserError('The selected fitness package does not have enough balance.')
        if service_package.start_date and service_package.start_date > booking_date:
            raise UserError('The selected fitness package is not active yet for this booking date.')
        if service_package.extended_date and service_package.extended_date < booking_date:
            raise UserError('The selected fitness package is expired for this booking date.')
        if service_package.usage_branch_ids and self.company_id not in service_package.usage_branch_ids:
            raise UserError('The selected fitness package is not valid for this branch.')
        if (
            self.class_schedule_id.class_period_type == 'normal'
            and service_package.class_period_type != 'normal'
        ):
            raise UserError('This class requires a peak-period fitness package.')

    def _ensure_new_package_starts_on_class_date(self):
        """Backdate first class-driven fitness starts to the class date."""
        self.ensure_one()
        service_package = self.service_package_id
        if not service_package or service_package.state != 'new' or service_package.start_date:
            return
        service_package.start_date = _get_booking_date_for_package_validation(
            self.class_start_datetime
        )



    # def _prepare_package_usage_vals(self):
    #     """
    #     Prepare the values for the package usage
    #     :return:
    #     """
    #     self.ensure_one()
    #     vals = {
    #         'partner_id': self.partner_id.id,
    #         'start_datetime': self.class_start_datetime,
    #         'package_type': 'service',
    #         'is_fitness': True,
    #         'qty': 0,
    #         'company_code': self.company_id.name,
    #         'product_activity_id': False,
    #         'credit_package_id': False,
    #         'deduction_date': (self.class_start_datetime + timedelta(hours=SGTZ)).date(),
    #         'service_package_id': self.service_package_id and self.service_package_id.id or False,
    #         'employee_id': False,
    #         'deductor_id': False,
    #     }
    #     return vals

    # def _get_same_day_package_usage(self):
    #     """
    #     Check if there is an existing package usage for the day with qty = 1. qty == 1 means that the package is a usage
    #     vs it is a penalty (where penalty_day > 0 and qty == 0)
    #     If none, create a new one and return in draft state
    #     """
    #     self.ensure_one()
    #
    #     service_package_id = self.service_package_id
    #     package_usage_id = service_package_id.get_same_day_package_usage(deduction_date=self.class_start_datetime)

        # class_date = (self.class_start_datetime + timedelta(hours=SGTZ)).date()
        # domain = [('package_type', '=', 'service'),
        #           ('service_package_id', '=', service_package_id.id),
        #           ('deduction_date', '=', class_date), ('state', 'in', ['used', 'draft']), ('qty', '=', 1)]
        # package_usage_ids = self.env['package.usage'].search(domain)
        # package_usage_id = package_usage_ids and package_usage_ids[0] or False
        #
        # if not package_usage_id:
        #     vals = self._prepare_package_usage_vals()
        #     vals['qty'] = 1
        #     package_usage_id = self.env['package.usage'].create(vals)
        # return package_usage_id


    def set_attended(self, online=False, allow_from_booked=False):
        """
        Set the booking to 'attended'. This is normally called from the class schedule.
        :return:
        """
        self.ensure_one()
        if self.state != 'show_up' and not online and not (allow_from_booked and self.state == 'booked'):
            msg = 'You can only set a booking to attended if it is show up'
            self.message_post(body=msg)
            return False

        self.state = 'attended'
        if self.class_schedule_id.state != 'completed':
            self.class_schedule_id.state = 'completed'

        self._set_service_package()
        self._validate_service_package_for_booking()
        self._ensure_new_package_starts_on_class_date()

        package_usage_id = self.service_package_id.get_same_day_package_usage(deduction_datetime=self.class_start_datetime)
        package_usage_id.company_code = self.company_id.name
        # package_usage_id = self._get_same_day_package_usage()
        self.package_usage_id = package_usage_id
        if package_usage_id.state != 'used':
            package_usage_id.button_confirm()
        return True

    def set_forfeited(self, user=False):
        """
        Set the booking to 'forfeited'.
        Assign the booking to a package_usage

        This is normally called from the class schedule end of the day closing.
        The penalty is not applied on the service package from this method. The penalties are calculated and applied
        from the package usages at the end of the day, because 1 package usage can be used for multiple bookings, so we
        need to wait for all bookings to be assigned first
        :return:
        """
        self.ensure_one()

        user = user or self.env.user.name
        if self.state == 'waiting_list':
            self.unlink()
            return False
        elif self.state != 'booked':
            msg = 'You can only set a booking to forfeited if it is booked'
            self.message_post(body=msg)
            return False

        self._set_service_package()
        self._validate_service_package_for_booking()
        self._ensure_new_package_starts_on_class_date()

        service_package_id = self.service_package_id
        if service_package_id.qty_unit in ['unit', 'entry']:
            package_usage_id = service_package_id.get_same_day_package_usage(deduction_datetime=self.class_start_datetime)
            package_usage_id.company_code = self.company_id.name
            # package_usage_id = self._get_same_day_package_usage()
            if package_usage_id.state != 'used':
                package_usage_id.button_confirm()

        else:
            vals = service_package_id.fitness_package_usage_prepare_vals(deduction_datetime=self.class_start_datetime)
            # vals = self._prepare_package_usage_vals()
            vals['qty'] = 0
            vals['penalty_day'] = 1
            package_usage_id = self.env['package.usage'].create(vals)
            package_usage_id.button_confirm()
        service_package_id.update_penalty_days()

        self.package_usage_id = package_usage_id
        self.state = 'forfeited'
        self.forfeited_by = user
        return True

    def button_set_forfeited(self):
        """
        Set the booking to 'forfeited' after company staff authentication
        Opens a wizard for badge and pin authentication
        :return:
        """
        self.ensure_one()
        if self.state != 'booked':
            raise UserError('You can only set a booking to forfeited if it is booked')

        if not self._can_user_forfeit_no_show():
            raise AccessError(
                'Only branch managers and above may start NO SHOW (forfeited) for a booking.'
            )

        schedule = self.class_schedule_id

        view = self.env.ref('am_fitness.view_wiz_booking_forfeited_authenticate')
        ctx = {
            'default_class_schedule_id': schedule.id,
            'set_forfeited_booking_id': self.id,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Staff Authentication',
            'res_model': 'wiz.booking.forfeited.authenticate',
            'view_mode': 'form',
            'views': [(view.id, 'form')],
            'view_id': view.id,
            'target': 'new',
            'context': ctx,
        }

    def button_reset(self):
        """
        Reset the booking to 'booked' - For testing and development purposes only
        :return:
        """
        self.ensure_one()
        is_over_booking_limit = self.class_schedule_id._is_overbooking_limit() if self.from_mobile_app else self.class_schedule_id.available <= 0

        self.state = 'waiting_list' if is_over_booking_limit else 'booked'
        if self.package_usage_id:
            domain = [('id', '!=', self.id),
                      ('package_usage_id', '=', self.package_usage_id.id),
                      ('state', 'in', ['attended'])]
            other_booking_count = self.env['class.booking'].search_count(domain)
            if other_booking_count == 0:
                self.package_usage_id.button_cancel()
                self.package_usage_id = False
        self.service_package_id.update_penalty_days()

        self.service_package_id = False
        return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }


    def _cleanup_package_usage_for_removal(self):
        for booking in self:
            package = booking.service_package_id
            usage = booking.package_usage_id

            if not usage:
                if package:
                    package.sudo().update_penalty_days()
                continue

            shared_booking_count = self.sudo().search_count([
                ('id', 'not in', self.ids),
                ('package_usage_id', '=', usage.id),
                ('state', 'in', ['attended', 'forfeited']),
            ])
            if shared_booking_count:
                booking.sudo().package_usage_id = False
                if package:
                    package.sudo().update_penalty_days()
                continue

            usage_sudo = usage.sudo()
            usage_sudo.button_cancel()
            booking.sudo().package_usage_id = False
            if package:
                package.sudo().update_penalty_days()
            usage_sudo.unlink()

    def button_remove_booking(self):
        """Permanently remove a cancelled/attended booking and its unshared usage."""
        bookings = self._with_user_company_access()
        if not bookings._can_user_remove_booking():
            raise AccessError('Only branch managers and above may remove class bookings.')

        invalid_bookings = bookings.filtered(
            lambda booking: booking.state not in ['cancelled', 'trainer_cancelled', 'forfeited', 'attended']
        )
        if invalid_bookings:
            raise UserError('Only cancelled, trainer cancelled, no show, or attended bookings can be removed.')

        bookings._cleanup_package_usage_for_removal()
        bookings.sudo().unlink()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }


    @api.model
    def apply_penalty(self, date=None):
        """
        Set forfeited to unattended bookings for offline classes
        For online classes, mark all booked members as attended (checked in)
        Apply the penalty to the service package
        :param date: date of class bookings
        :return:
        """
        if not date:
            date = fields.Date.context_today(self)

        begin_datetime_tz = datetime(date.year, date.month, date.day, 0, 0, 0) - timedelta(hours=SGTZ) + timedelta(days=1)
        end_datetime_tz = begin_datetime_tz - timedelta(days=5) - timedelta(minutes=1)
        unattended_booking_domain = [('class_start_datetime', '<=', begin_datetime_tz),
                                     ('class_start_datetime', '>=', end_datetime_tz),
                                     ('state', 'in', ['booked']),
                                     ]
        unattended_booking_ids = self.sudo().search(unattended_booking_domain)


        for rec in unattended_booking_ids:
            # Check if the class is online
            if rec.class_schedule_id.is_online:
                # For online classes, mark all booked members as attended (checked in)
                rec.set_attended(online=True)
                
            else:
                # For offline classes, mark as forfeited (no show)
                rec.set_forfeited()
                # rec.service_package_id.update_penalty_days()

    def button_book_class(self):
        '''
        Provides users with a standardized booking interface from the class.booking and class.schedule.
        '''
        self.ensure_one()
        ctx_schedule_id = self.env.context.get('default_class_schedule_id')
        class_schedule = self.class_schedule_id

        if not class_schedule and ctx_schedule_id:
            class_schedule = self.env['class.schedule'].sudo().browse(ctx_schedule_id)

        if not class_schedule or not class_schedule.exists():
            raise ValidationError('Class schedule not found.')

        class_schedule.button_book_class()
