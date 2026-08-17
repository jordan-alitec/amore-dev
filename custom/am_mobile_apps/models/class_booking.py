import logging

import requests

from odoo import fields, models


_logger = logging.getLogger(__name__)


class ClassBooking(models.Model):
    _inherit = 'class.booking'

    def _amore_waitlist_update_api_config(self):
        """Return (url, auth_header_value, timeout_seconds) for the waitlist update endpoint."""
        icp = self.env['ir.config_parameter'].sudo()
        url_raw = (icp.get_param('amore.waitlist_update_api_url') or '').strip()
        url = icp.amore_mobile_apps_url(url_raw) if url_raw else False
        auth = (icp.get_param('amore.waitlist_update_api_auth') or '').strip()
        try:
            timeout = int(icp.get_param('amore.waitlist_update_api_timeout') or 15)
        except Exception:
            timeout = 15
        return url, auth, max(timeout, 1)

    def _amore_waitlist_update_format_sg_datetime(self, dt):
        if not dt:
            return False
        try:
            dt_sg = fields.Datetime.context_timestamp(self.with_context(tz='Asia/Singapore'), dt)
            return dt_sg.isoformat(sep='T')
        except Exception:
            return fields.Datetime.to_string(dt)

    def _amore_prepare_waitlist_update(self, event):
        """Build a single update dict (not wrapped in {updates: []}) for this booking."""
        self.ensure_one()
        if not self.partner_id or not self.partner_id.membership:
            return False
        schedule = self.class_schedule_id
        if not schedule:
            return False

        update = {
            'membership_id': self.partner_id.membership,
            'booking_id': self.id,
            'class_id': schedule.class_id.id if schedule.class_id else False,
            'event': event,
            'start_datetime': self._amore_waitlist_update_format_sg_datetime(schedule.start_datetime),
        }

        if schedule.class_id and schedule.class_id.name:
            update['class_name'] = schedule.class_id.name

        if event == 'promoted':
            update['end_datetime'] = self._amore_waitlist_update_format_sg_datetime(schedule.end_datetime)
            if schedule.company_id and schedule.company_id.name:
                update['branch_name'] = schedule.company_id.name

        return update

    def _amore_send_waitlist_update(self, event):
        """Call the external app endpoint to sync waitlist state. Non-blocking: logs errors only."""
        url, auth, timeout = self._amore_waitlist_update_api_config()
        if not url:
            _logger.info(
                'Waitlist update sync skipped because amore.waitlist_update_api_url is not configured.'
            )
            return

        for booking in self:
            try:
                update = booking._amore_prepare_waitlist_update(event)
                if not update:
                    continue

                headers = {
                    'Content-Type': 'application/json',
                }
                if auth:
                    headers['Authorization'] = auth

                payload = {'updates': [update]}
                response = requests.post(url, json=payload, headers=headers, timeout=timeout)
                if not response.ok:
                    _logger.warning(
                        'Waitlist update API failed (status=%s, booking_id=%s): %s',
                        response.status_code,
                        booking.id,
                        (response.text or '')[:300],
                    )
            except Exception as exc:
                _logger.exception('Waitlist update API error (booking_id=%s): %s', booking.id, exc)

    def button_set_cancelled(self):
        self.ensure_one()
        was_waiting_list = self.state == 'waiting_list'
        result = super().button_set_cancelled()
        if was_waiting_list and self.state == 'cancelled':
            self._amore_send_waitlist_update('cancelled')
        return result

    def action_transfer_from_waiting_list(self):
        self.ensure_one()
        was_waiting_list = self.state == 'waiting_list'
        result = super().action_transfer_from_waiting_list()
        if was_waiting_list and self.state == 'booked':
            self._amore_send_waitlist_update('promoted')
        return result
