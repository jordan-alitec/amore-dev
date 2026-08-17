from odoo import api, fields, models
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging


OCCUPYING_STATES_CLASS = ['booked', 'show_up', 'attended', 'forfeited']


_logger = logging.getLogger(__name__)

TZ = 8

class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Deprecated fields - to be removed
    fitness_suspension_from = fields.Date(string='Fitness Suspension From', help='Date from which the fitness packages are suspended')
    fitness_suspension_to = fields.Date(string='Fitness Suspension To', help='Date until which the fitness packages are suspended')
    # --------

    suspension_history_ids = fields.One2many('partner.suspension.history', 'partner_id', string='Suspension History')
    wellness_booking_count = fields.Integer(string='Wellness Bookings', compute='_compute_booking_counts')
    fitness_booking_count = fields.Integer(string='Fitness Class Bookings', compute='_compute_booking_counts')

    def _compute_booking_counts(self):
        for rec in self:
            rec.wellness_booking_count = self.env['service.booking'].search_count([
                ('partner_id', '=', rec.id),
            ])
            rec.fitness_booking_count = self.env['class.booking'].search_count([
                ('partner_id', '=', rec.id),
            ])

    def show_wellness_bookings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership} - Wellness Bookings',
            'res_model': 'service.booking',
            'view_mode': 'tree,form',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def show_fitness_class_bookings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership} - Fitness Class Bookings',
            'res_model': 'class.booking',
            'view_mode': 'tree,form',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def _get_eligible_gym_packages(self, booking_date=None, peak_periods=False, company_id=False):
        self.ensure_one()
        booking_date = booking_date or fields.Date.today()
        if isinstance(booking_date, datetime):
            booking_date = booking_date.date()

        fitness_package_domain = [
            ('partner_id', '=', self.id),
            ('product_id.division', '=', 'fitness'),
            ('state', 'in', ['new', 'valid', 'extended']),
            ('qty', '>', 0),
        ]

        if peak_periods:
            fitness_package_domain.append(('class_period_type', '=', 'normal'))

        service_package_ids = self.env['service.package'].sudo().search(fitness_package_domain)
        active_fitness_package = self.env['service.package'].sudo().search([
            ('partner_id', '=', self.id),
            ('product_id.division', '=', 'fitness'),
            ('state', 'in', ['valid', 'extended']),
            ('qty', '>', 0),
        ], limit=1)
        if active_fitness_package:
            service_package_ids = service_package_ids.filtered(lambda r: r.state in ['valid', 'extended'])

        eligible_packages = service_package_ids.filtered(
            lambda r: (not r.start_date or r.start_date <= booking_date)
            and (not r.extended_date or r.extended_date >= booking_date)
            and (
                not company_id
                or not r.usage_branch_ids
                or company_id in r.usage_branch_ids.ids
            )
        )
        return eligible_packages.sorted(key=lambda r: (r.extended_date or date.max, r.id))

    def get_single_gym_package(self, booking_date=None, peak_periods=False, company_id=False):
        """
        for a singleton, return the valid gym package (there can be only one valid gym package at a time),
        or the next one (state = 'new') if none is valid
        """
        self.ensure_one()
        eligible_packages = self._get_eligible_gym_packages(
            booking_date=booking_date,
            peak_periods=peak_periods,
            company_id=company_id,
        )
        fitness_package_id = eligible_packages[:1]

        if not fitness_package_id:
            return {}

        product = fitness_package_id.product_id

        return {
            'id': fitness_package_id and fitness_package_id.id,
            'name': fitness_package_id.name or '',
            'product_id': {
                'id': product.id,
                'name': product.name or 'Gym Package'
            },
        }

    def get_current_gym_package(self):
        """
        for a singleton, return the valid gym package (there can be only one valid gym package at a time)
        """
        self.ensure_one()
        today = fields.Date.today()
        domain = [('division', '=', 'fitness'), ('partner_id', '=', self.id),
                  ('state', 'in', ['valid', 'extended']),
                  ('extended_date', '>=', today), ('qty', '>', 0)]

        fitness_package_ids = self.env['service.package'].search(domain, order='extended_date')
        return fitness_package_ids and fitness_package_ids[0] or False


    def get_gym_package_at_date(self, booking_date=None):
        """
        for a singleton, return the valid gym package at the booking date (there can be only one valid gym package at a time)
        The booking date MUST be in the past (< today)
        :booking_date: date
        """
        self.ensure_one()
        booking_date = booking_date or fields.Date.today()

        domain = [('division', '=', 'fitness'), ('partner_id', '=', self.id),
                  ('state', 'not in', ['new', 'cancelled']),
                  ('start_date', '<=', booking_date), ('extended_date', '>=', booking_date)]

        fitness_package_ids = self.env['service.package'].search(domain, order='extended_date desc')
        return fitness_package_ids and fitness_package_ids[0] or False


    def _get_fitness_suspension_for_booking_date(self, booking_date):
        """Return the confirmed suspension history that blocks a fitness booking date."""
        self.ensure_one()
        if isinstance(booking_date, datetime):
            booking_date = booking_date.date()
        return self.suspension_history_ids.filtered(
            lambda r: r.state == 'done'
            and r.from_date
            and r.to_date
            and r.from_date <= booking_date <= r.to_date
        )[:1]

    def _get_fitness_suspension_booking_block_message(self, booking_date):
        suspension = self._get_fitness_suspension_for_booking_date(booking_date)
        if not suspension:
            return False
        return (
            f"There is a suspension request from "
            f"{fields.Date.to_string(suspension.from_date)} to "
            f"{fields.Date.to_string(suspension.to_date)}"
        )

    def has_valid_gym_package(self, booking_date=None, peak_periods=False, company_id=False, include_waiting_list=False):
        """
        Return True if the member has a valid gym package for the booking date.
        Booking permission is based on the package validity window for the selected
        date, not on how many class bookings already exist.
        """
        self.ensure_one()
        booking_date = booking_date or fields.Date.today()
        if isinstance(booking_date, datetime):
            booking_date = booking_date.date()

        suspension_ids = self._get_fitness_suspension_for_booking_date(booking_date)
      
        if suspension_ids:
            _logger.info("Fitness booking blocked by an active suspension")
            return False

        eligible_packages = self._get_eligible_gym_packages(
            booking_date=booking_date,
            peak_periods=peak_periods,
            company_id=company_id,
        )

        # Eligible packages already enforce the booking date range, branch and peak-period rules.
        # Keep the waiting-list flag for backward compatibility, but do not block multiple
        # bookings on the same valid day.
        res = bool(eligible_packages)
        if res:
            _logger.info("Fitness package eligibility check passed")
        else:
            _logger.info("Fitness package eligibility check failed")
        return res


    def check_member_availability(self, start_datetime, end_datetime, **kwargs):
        """
        Extend member availability to include Fitness Class bookings.
        Returns True if available, False if there is any overlapping class booking in occupying states.
        """
        self.ensure_one()
        if not start_datetime or not end_datetime:
            return True

        exclude_model = kwargs.get('exclude_model')
        exclude_id = kwargs.get('exclude_id')
        target_company = kwargs.get('target_company') or self.env.company
        has_overlap = bool(
            self._get_member_activity_conflict(
                start_datetime,
                end_datetime,
                exclude_model=exclude_model,
                exclude_id=exclude_id,
                target_company=target_company,
            )
        )
        # Chain to base and other modules
        return not has_overlap and super(ResPartner, self).check_member_availability(
            start_datetime,
            end_datetime,
            **kwargs,
        )

    def has_a_booking_past_period(self, date_from, date_to):
        """
        Check if there are any bookings done in the past period from date_from to date_to
        """
        self.ensure_one()
        if not date_from or not date_to:
            raise UserError('Both start and end dates must be provided.')

        if date_from > date_to:
            raise UserError('Start date cannot be after end date.')

        datetime_from = self.convert_date_to_datetime_tz(date_from)
        datetime_to = self.convert_date_to_datetime_tz(date_to)

        now = fields.Datetime.now()
        if datetime_to >= now or datetime_from >= now:
            raise UserError('The period must be in the past.')

        booking_domain = [('partner_id', '=', self.id),
                          ('class_start_datetime', '>=', datetime_from),
                          ('class_start_datetime', '<=', datetime_to + timedelta(days=1) - timedelta(seconds=1)),
                          ('state', 'in', ['attended', 'booked', 'waiting_list'])]

        booking_count = self.env['class.booking'].search_count(booking_domain)
        return booking_count > 0

    def has_a_booking_future_period(self, date_from, date_to):
        """
        Check if there are any bookings done in the future period from date_from to date_to
        """

        self.ensure_one()
        if not date_from or not date_to:
            raise UserError('Both start and end dates must be provided.')

        if date_from > date_to:
            raise UserError('Start date cannot be after end date.')

        now = fields.Datetime.now()
        now_tz = now + timedelta(hours=TZ)
        today_tz = now_tz.date()

        if date_to < today_tz or date_from < today_tz:
            raise UserError('The period must be in the future.')

        datetime_from = self.convert_date_to_datetime_tz(date_from)
        datetime_to = self.convert_date_to_datetime_tz(date_to)

        booking_domain = [('partner_id', '=', self.id),
                          ('class_start_datetime', '>=', datetime_from),
                          ('class_start_datetime', '<=', datetime_to + timedelta(days=1) - timedelta(seconds=1)),
                          ('state', 'in', ['booked', 'waiting_list'])]
        booking_count = self.env['class.booking'].search_count(booking_domain)
        return booking_count > 0

    @api.model
    def convert_date_to_datetime_tz(self, date_value):
        """
        Convert a date to a datetime with timezone adjustment
        """
        if not date_value:
            return False
        date_str = date_value.strftime('%Y-%m-%d')
        datetime_str = f"{date_str} 08:00:00"       # Assuming TZ is +8
        datetime_value = datetime.strptime(datetime_str, '%Y-%m-%d %H:%M:%S')
        return datetime_value


    def action_view_package_extension(self):
        self.ensure_one()
        if not self.env.user.has_group('am_view_access.cap_package_extension_manage'):
            raise AccessError(self.env._('You do not have access to package extensions.'))
        return {
            'name': 'Package Extensions',
            'type': 'ir.actions.act_window',
            'res_model': 'package.extension',
            'view_mode': 'tree,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }
