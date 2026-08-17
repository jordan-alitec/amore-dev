from odoo import api, fields, models
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging


OCCUPYING_STATES_PT = ['book', 'checked_in', 'complete']


_logger = logging.getLogger(__name__)

TZ = 8

class ResPartner(models.Model):
    _inherit = 'res.partner'

    def get_single_pt_package(self, booking_date=None):
        """
        for a singleton, return the valid pt package (there can be only one valid gym package at a time)
        """
        self.ensure_one()
        entry_datetime_naive = booking_date or fields.Datetime.today()
        if isinstance(entry_datetime_naive, str):
            entry_datetime_naive = datetime.strptime(entry_datetime_naive, "%Y-%m-%d %H:%M:%S")
        entry_datetime_utc = entry_datetime_naive + timedelta(hours=TZ)
        entry_date = entry_datetime_utc.date()

        domain = [
            ('division', '=', 'pt'),
            ('partner_id', '=', self.id),
            '|',
            ('state', '=', 'new'),
            '&',
            '|',
            ('expiry_date', '>=', entry_date),
            ('expiry_date', '=', False),
            ('state', '=', 'valid')
        ]

        pt_package_ids = self.env['service.package'].search(domain,order='id asc')
        pt_package_id = pt_package_ids and pt_package_ids[0] or False

        return pt_package_id

    def has_valid_pt_package(self, booking_date=None):
        """
        return True if the member has or will have a valid gym package for the booking date
        """
        self.ensure_one()

        entry_datetime_naive = booking_date or fields.Datetime.today()
        if isinstance(entry_datetime_naive, str):
            entry_datetime_naive = fields.Datetime.from_string(entry_datetime_naive)
        entry_datetime_utc = entry_datetime_naive + timedelta(hours=TZ)
        booking_date = entry_datetime_utc.date()


        fitness_package_domain = [('partner_id', '=', self.id),
                                  ('division', '=', 'pt'),
                                  ('state', 'in', ['new', 'valid']),
                                  '|', ('qty', '>', 0),
                                  ('expiry_date', '>=', booking_date)]

        service_package_ids = self.env['service.package'].search(fitness_package_domain)

        # Count only this member's active PT reservations that still block future usage.
        booking_domain = [
            ('package_id.partner_id', '=', self.id),
            ('package_id.division', '=', 'pt'),
            ('state', '=', 'book'),
            '|',
            ('booking_id', '=', False),
            ('booking_id.datetime_start', '>=', entry_datetime_naive),
        ]
        service_package_reservation = self.env['service.package.reservation'].sudo().search_count(booking_domain)


        # Current package
        current_package_id = service_package_ids.filtered(lambda r: r.state == 'valid' and r.qty > 0)
        base_qty = 0

        if current_package_id and (not current_package_id[0].expiry_date or current_package_id[0].expiry_date >= booking_date):
            active_package_id = current_package_id[0]
            base_qty += active_package_id.qty
            if base_qty - service_package_reservation > 0:
                return True

        # additional packages
        other_package_ids = service_package_ids.filtered(lambda r: r.state == 'new')
        added_entries = other_package_ids and sum(other_package_ids.mapped('qty')) or 0
        base_qty += added_entries

        # if base + additional packages entries > current bookings, return True
        res = base_qty - service_package_reservation > 0
        return res

    def check_member_availability(self, start_datetime, end_datetime, **kwargs):
        """
        Extend member availability to include Personal Trainer bookings.
        Returns True if available, False if there is any overlapping PT booking in occupying states.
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
        # Combine with super() to allow other modules to add more sources of conflicts
        return not has_overlap and super(ResPartner, self).check_member_availability(start_datetime, end_datetime, **kwargs)
