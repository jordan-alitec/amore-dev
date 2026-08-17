from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class EmployeeCalendarAvailable(models.Model):
    _name = 'employee.calendar.available'
    _description = 'Employee Availability Calendar'

    # It is assumed that each record should span only one day
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    available_datetime_start = fields.Datetime(string='Available Date start', required=True)
    available_datetime_end = fields.Datetime(string='Available Date end', required=True)
    off_day = fields.Boolean(string='Off Day', default=False)

    @api.constrains('available_datetime_start', 'available_datetime_end')
    def _check_dates(self):
        for record in self:
            if record.available_datetime_start > record.available_datetime_end:
                raise UserError('End time must be AFTER start time')

    @api.model
    def get_available_slots(self, employee_ids, date):
        if not isinstance(employee_ids, (list, tuple)):
            employee_ids = [employee_ids]

        domain = [
            ('employee_id', 'in', employee_ids),
            ('available_datetime_start', '>=', f"{date} 00:00:00"),
            ('available_datetime_end', '<=', f"{date} 23:59:59"),
        ]
        records = self.search_read(domain, ['employee_id', 'available_datetime_start', 'available_datetime_end'])

        result = {}
        if records:
            for record in records:
                emp_id = record['employee_id'][0]
                if emp_id not in result:
                    result[emp_id] = []

                result[emp_id].append({
                    'start': record['available_datetime_start'],
                    'end': record['available_datetime_end']
                })
        return result

    @api.model
    def create_30_days_availability_utc(self, employee_ids=None, start_date=None):
        """
        Create 30 days of availability for employees (UTC 00:00 to UTC 12:00 per day).
        For testing: avoids creating records one by one.

        :param employee_ids: list of hr.employee ids, or None for all active employees
        :param start_date: date string 'YYYY-MM-DD' or None for today (UTC)
        :return: number of created records
        """


        employees = self.env['hr.employee'].sudo().search([('active', '=', True)])
    
        employee_ids = employees.ids
  
        if not employee_ids:
            _logger.warning("create_30_days_availability_utc: no employees found")
            return 0

        if start_date is None:
            start_dt = datetime.utcnow().date()
        else:
            start_dt = datetime.strptime(str(start_date)[:10], '%Y-%m-%d').date()

        to_create = []
        for day_offset in range(30):
            day = start_dt + timedelta(days=day_offset)
            day_str = day.strftime('%Y-%m-%d')
            start_utc = f"{day_str} 00:00:00"
            end_utc = f"{day_str} 12:00:00"
            for emp_id in employee_ids:
                to_create.append({
                    'employee_id': emp_id,
                    'available_datetime_start': start_utc,
                    'available_datetime_end': end_utc,
                    'off_day': False,
                })

        created = self.create(to_create)
        _logger.info(
            "create_30_days_availability_utc: created %s records for %s employees from %s",
            len(created), len(employee_ids), start_dt,
        )
        return len(created)

    @api.model
    def deduplicate_availability(self, employee_ids=None, date_from=None, date_to=None):
        """
        Remove duplicate availability rows per employee per day.

        Rule:
        - For each employee/day, keep only the latest record (highest id).
        - Delete older duplicates.

        :param employee_ids: optional list of employee ids
        :param date_from: optional 'YYYY-MM-DD'
        :param date_to: optional 'YYYY-MM-DD'
        :return: dict summary
        """
        # If no employee list is provided, target all active employees.
        if employee_ids is None:
            employee_ids = self.env['hr.employee'].sudo().search([('active', '=', True)]).ids

        # Full deduplication by default: all days for the targeted employees.
        # Optional date filters are still supported when explicitly passed.
        domain = []
        if employee_ids is not None:
            # `employee_ids=[]` should intentionally process nothing.
            domain.append(('employee_id', 'in', employee_ids))
        if date_from:
            domain.append(('available_datetime_start', '>=', f"{str(date_from)[:10]} 00:00:00"))
        if date_to:
            domain.append(('available_datetime_start', '<=', f"{str(date_to)[:10]} 23:59:59"))

        deleted_count = 0
        processed_groups = 0
        records = self.sudo().search(domain, order='employee_id, available_datetime_start asc, id asc')
        grouped = {}
        for rec in records:
            day_key = fields.Datetime.context_timestamp(rec, rec.available_datetime_start).date()
            key = (rec.employee_id.id, day_key)
            grouped.setdefault(key, self.browse())
            grouped[key] |= rec

        for _key, same_day_records in grouped.items():
            if len(same_day_records) <= 1:
                continue
            keep_record = same_day_records.sorted(key=lambda r: r.id, reverse=True)[:1]
            duplicates = same_day_records - keep_record
            deleted_count += len(duplicates)
            processed_groups += 1
            duplicates.unlink()

        _logger.info(
            "deduplicate_availability: processed_groups=%s deleted_count=%s",
            processed_groups,
            deleted_count,
        )
        return {
            'scanned_count': len(records),
            'processed_groups': processed_groups,
            'deleted_count': deleted_count,
        }

    def action_deduplicate_all_availability(self):
        """
        Button action: deduplicate all employee availability records.
        """
        summary = self.sudo().deduplicate_availability()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Deduplication Completed',
                'message': (
                    "Scanned: %(scanned)s | Processed groups: %(groups)s | Removed duplicates: %(deleted)s"
                    % {
                        'scanned': summary.get('scanned_count', 0),
                        'groups': summary.get('processed_groups', 0),
                        'deleted': summary.get('deleted_count', 0),
                    }
                ),
                'sticky': False,
                'type': 'success',
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }
