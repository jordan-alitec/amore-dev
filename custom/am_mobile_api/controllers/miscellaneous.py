# -*- coding: utf-8 -*-

import json
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

import psycopg2

from odoo import http, fields
from odoo.http import request
from odoo.exceptions import ValidationError, UserError, AccessError
from odoo.osv import expression
from .general import AmoreApiController

_logger = logging.getLogger(__name__)


class MiscellaneousApiController(AmoreApiController):
    """
    Miscellaneous API Controller
    """

    @http.route('/amore/api/branch_list', type='http', auth='none', methods=['GET'], csrf=False)
    def get_branch_list(self, **kw):
        """
        Get all branches.
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=err.get('code', 401))

        branches = request.env['res.company'].sudo().search([])
        return request.make_json_response({
            'success': True,
            'branches': [{
                'id': branch.id,
                'name': branch.name,
                'branch_code': branch.company_registry,
                'is_fitness_branch': bool(branch.is_fitness_branch),
                'is_wellness_branch': bool(branch.is_wellness_branch),
                'is_pt_branch': bool(branch.is_pt_branch),
            } for branch in branches],
        })

    @http.route('/amore/api/job_position', type='http', auth='none', methods=['GET'], csrf=False)
    def get_job_position_list(self, **kw):
        """
        Get all branches.
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=err.get('code', 401))

        job_list = request.env['hr.job'].sudo().search([])
        return request.make_json_response({
            'success': True,
            'branches': [{'id': job.id, 'name': job.name} for job in job_list]
        })

    @http.route('/amore/api/employee_list', type='http', auth='none', methods=['GET'], csrf=False)
    def get_employee_list(self, **params):
        """
        Get all employees.
        Params:
        - roles: optional string or CSV (instructor, therapist, personal_trainer). Filters hr.job using boolean flags.
        - job_position_id: optional int or CSV. Filters employees by their exact hr.job.
        - employee_id: optional int or CSV. If omitted, `roles` must be provided.
        - branch_code: optional string. Filters res.company using company_registry.
        """
        domain = []
        job_position_ids = []
        if params.get('job_position_id'):
            try:
                job_position_ids = [
                    int(job_id)
                    for job_id in str(params.get('job_position_id')).split(',')
                    if job_id.strip()
                ]
            except ValueError:
                return request.make_json_response({
                    'success': False,
                    'error': 'job_position_id must be an integer or comma-separated integers'
                }, status=400)

            jobs = request.env['hr.job'].sudo().browse(job_position_ids).exists()
            missing_job_ids = sorted(set(job_position_ids) - set(jobs.ids))
            if missing_job_ids:
                return request.make_json_response({
                    'success': False,
                    'error': 'job_position_id not found',
                    'missing_job_position_ids': missing_job_ids,
                }, status=404)
            domain.append(('job_id', 'in', jobs.ids))

        roles = params.get('roles')
        if roles:
            role_list = roles.split(',')
            for role in role_list:
                if role == 'instructor':
                    domain.append(('job_id.is_instructor', '=', True))
                elif role == 'therapist':
                    domain.append(('job_id.is_therapist', '=', True))
                elif role == 'personal_trainer':
                    domain.append(('job_id.is_personal_trainer', '=', True))

        if params.get('employee_id'):
            domain.append(('id', 'in', params.get('employee_id').split(',')))

        if params.get('branch_code'):
            company = request.env['res.company'].sudo().search([('company_registry', '=', params.get('branch_code'))],
                                                               limit=1)
            if company:
                domain.append(('company_id', '=', company.id))
            else:
                return request.make_json_response({
                    'success': False,
                    'error': 'branch_code not found'
                })

        employees = request.env['hr.employee'].sudo().search(domain)

        return request.make_json_response({
            'success': True,
            'employee': [{
                'id': employee.id,
                'name': employee.name,
                'short_code': employee.short_code,
                'barcode': employee.barcode,
                'job_position_id': employee.job_id.id if employee.job_id else None,
                'job_position_name': employee.job_id.name if employee.job_id else None,
                'job_id': employee.job_id.id if employee.job_id else None,
                'job_name': employee.job_id.name if employee.job_id else None,
            } for employee in employees]
        })

    def set_roster(self, **kw):
        """
        Set roster.
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=err.get('code', 401))

        roster = request.env['hr.roster'].sudo().create(kw)
        return request.make_json_response({
            'success': True,
            'roster': roster.id
        })

    def _get_busy_windows_for_employees(
        self, employee_ids, day_start_str, day_end_str,
        branch_company=None, include_wellness_bookings=False
    ):
        """
        Return busy time windows per employee from class.schedule, trainer.booking,
        and optionally service.booking (wellness). Used to compute free slots.
        Returns defaultdict(list) mapping employee_id -> [(start_dt, end_dt), ...].
        """
        DATETIME_FMT = '%Y-%m-%d %H:%M:%S'
        busy_map = defaultdict(list)
        if not employee_ids:
            return busy_map

        def _to_dt(raw, fmt=DATETIME_FMT):
            if raw is None:
                return None
            if hasattr(raw, 'date'):
                return raw
            if isinstance(raw, str):
                return datetime.strptime(raw.strip()[:19], fmt)
            return fields.Datetime.to_datetime(raw)

        # class.schedule (instructor / replacement_instructor)
        Schedule = request.env['class.schedule'].sudo()
        schedule_domain = [
            ('state', 'not in', ['cancelled', 'trainer_cancelled']),
            ('start_datetime', '<=', day_end_str),
            ('end_datetime', '>=', day_start_str),
            '|',
            ('instructor_id', 'in', employee_ids),
            ('replacement_instructor_id', 'in', employee_ids),
        ]
        if branch_company:
            schedule_domain.append(('company_id', '=', branch_company.id))
        schedules = Schedule.search_read(
            schedule_domain,
            ['instructor_id', 'replacement_instructor_id', 'start_datetime', 'end_datetime']
        )
        for rec in schedules:
            start_dt = _to_dt(rec['start_datetime'])
            end_dt = _to_dt(rec['end_datetime'])
            if not start_dt or not end_dt:
                continue
            for field_name in ('instructor_id', 'replacement_instructor_id'):
                field_val = rec.get(field_name)
                if field_val and field_val[0] in employee_ids:
                    busy_map[field_val[0]].append((start_dt, end_dt))

        # trainer.booking
        TrainerBooking = request.env['trainer.booking'].sudo()
        booking_domain = [
            ('trainer_id', 'in', employee_ids),
            ('state', 'in', ['book', 'checked_in', 'complete']),
            ('datetime_start', '<=', day_end_str),
            ('datetime_end', '>=', day_start_str),
        ]
        if branch_company:
            booking_domain.append(('company_id', '=', branch_company.id))
        bookings = TrainerBooking.search_read(
            booking_domain,
            ['trainer_id', 'datetime_start', 'datetime_end']
        )
        for rec in bookings:
            trainer = rec.get('trainer_id')
            if not trainer or trainer[0] not in employee_ids:
                continue
            start_dt = _to_dt(rec['datetime_start'])
            end_dt = _to_dt(rec['datetime_end'])
            if start_dt and end_dt:
                busy_map[trainer[0]].append((start_dt, end_dt))

        # service.booking (wellness) - optional
        if include_wellness_bookings:
            ServiceBooking = request.env['service.booking'].sudo()
            svc_domain = [
                ('therapist_id', 'in', employee_ids),
                ('state', 'not in', ['waiting_list', 'cancelled']),
                ('datetime_start', '<=', day_end_str),
                ('datetime_end', '>=', day_start_str),
            ]
            svc_bookings = ServiceBooking.search_read(
                svc_domain,
                ['therapist_id', 'datetime_start', 'datetime_end']
            )
            for rec in svc_bookings:
                therapist = rec.get('therapist_id')
                if not therapist or therapist[0] not in employee_ids:
                    continue
                start_dt = _to_dt(rec['datetime_start'])
                end_dt = _to_dt(rec['datetime_end'])
                if start_dt and end_dt:
                    busy_map[therapist[0]].append((start_dt, end_dt))

        return busy_map

    @http.route('/amore/api/employee_availability', type='http', auth='none', methods=['GET'], csrf=False)
    def get_employee_availability(self, **kw):
        """
        Return availability slots per employee.

        Params:
        - range: optional integer. If provided, start from today for `range` days (max 60).
        - date_from/date_to: required if `range` is not provided. `date_to` required when `date_from` is set.
        - job: optional string or CSV (therapist, personal_trainer, instructor). Filters hr.job using boolean flags.
        - employee_id: optional int or CSV. If omitted, `job` must be provided.
        - branch_code: optional string. Filters by res.company.company_registry (same as branch_list's branch_code).
        - roster_only: boolean. When false, remove overlapping windows coming from class.schedule and trainer.booking.
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=err.get('code', 401))

        def _http_err(message, code=400):
            return request.make_json_response(
                self._error_response(message, code),
                status=code,
            )

        DATETIME_FMT = '%Y-%m-%d %H:%M:%S'
        DATE_FMT = '%Y-%m-%d'
        MAX_RANGE_DAYS = 60

        def _parse_bool(val):
            if isinstance(val, bool):
                return val
            if val is None:
                return False
            return str(val).strip().lower() in ('1', 'true', 't', 'yes', 'y')

        def _parse_employee_ids(raw):
            if not raw:
                return []
            values = []
            try:
                for item in str(raw).split(','):
                    item = item.strip()
                    if not item:
                        continue
                    values.append(int(item))
            except ValueError:
                raise ValueError('employee_id must be an integer or comma-separated integers')
            return values

        def _subtract_busy(slots, busy_windows):
            if not busy_windows:
                return slots
            busy_sorted = sorted(busy_windows, key=lambda pair: pair[0])
            remaining = []
            for slot in slots:
                fragments = [(slot['start'], slot['end'])]
                for busy_start, busy_end in busy_sorted:
                    updated = []
                    for frag_start, frag_end in fragments:
                        if busy_end <= frag_start or busy_start >= frag_end:
                            updated.append((frag_start, frag_end))
                            continue
                        if busy_start > frag_start:
                            updated.append((frag_start, busy_start))
                        if busy_end < frag_end:
                            updated.append((busy_end, frag_end))
                    fragments = [(fs, fe) for fs, fe in updated if fe > fs]
                    if not fragments:
                        break
                for frag_start, frag_end in fragments:
                    remaining.append({'start': frag_start, 'end': frag_end, 'off_day': slot.get('off_day', False)})
            return remaining

        def _group_slots(slots):
            grouped = {}
            for slot in slots:
                start_dt = slot['start']
                end_dt = slot['end']
                if end_dt <= start_dt:
                    continue
                day_key = start_dt.strftime('%Y-%m-%d')
                start_local = (start_dt).strftime('%H:%M:%S')
                end_local = (end_dt).strftime('%H:%M:%S')
                grouped.setdefault(day_key, []).append({
                    'start': start_local,
                    'end': end_local,
                })
            return grouped

        roster_only = _parse_bool(kw.get('roster_only', True))
        raw_range = kw.get('range')
        date_from_str = (kw.get('date_from') or '').strip()
        date_to_str = (kw.get('date_to') or '').strip()
        branch_code_param = (kw.get('branch_code') or '').strip()

        if date_to_str and not date_from_str:
            return _http_err('date_from is required when date_to is provided')

        try:
            employee_ids_filter = _parse_employee_ids(kw.get('employee_id'))
        except ValueError as exc:
            return _http_err(str(exc))

        job_param = (kw.get('job') or kw.get('job_type') or '').strip()
        job_tokens = [token.strip().lower() for token in job_param.split(',') if token.strip()]

        # Determine date window
        if date_from_str:
            try:
                start_date = datetime.strptime(date_from_str, DATE_FMT).date()
            except ValueError:
                return _http_err('date_from must be in format YYYY-MM-DD')
            if not date_to_str:
                return _http_err('date_to is required when date_from is provided')
            try:
                end_date = datetime.strptime(date_to_str, DATE_FMT).date()
            except ValueError:
                return _http_err('date_to must be in format YYYY-MM-DD')
            if end_date < start_date:
                return _http_err('date_to must be on or after date_from')
            days = (end_date - start_date).days + 1
        elif raw_range:
            try:
                days = int(raw_range)
            except (TypeError, ValueError):
                return _http_err('range must be an integer')
            if days < 1:
                return _http_err('range must be at least 1')
            start_date = fields.Date.today()
            end_date = start_date + relativedelta(days=days - 1)
        else:
            return _http_err('Either range or date_from/date_to must be provided')

        if days > MAX_RANGE_DAYS:
            return _http_err('Date range cannot exceed 60 days')

        day_start_str = f"{start_date} 00:00:00"
        day_end_str = f"{end_date} 23:59:59"
        branch_company = None
        if branch_code_param:
            branch_company = request.env['res.company'].sudo().search(
                [('company_registry', '=', branch_code_param)], limit=1
            )
            if not branch_company:
                return _http_err('branch_code not found', 404)

        # Prepare employee domain
        employee_domain = []
        if branch_company:
            employee_domain.append(('company_id', '=', branch_company.id))
        if employee_ids_filter:
            employee_domain.append(('id', 'in', employee_ids_filter))

        job_field_map = {
            'therapist': 'is_therapist',
            'personal_trainer': 'is_personal_trainer',
            'instructor': 'is_instructor',
        }
        if job_tokens:
            job_domain = []
            for token in job_tokens:
                field_name = job_field_map.get(token)
                if not field_name:
                    return _http_err('job must be one of: therapist, personal_trainer, instructor')
                if not job_domain:
                    job_domain = [(field_name, '=', True)]
                else:
                    job_domain = expression.OR([job_domain, [(field_name, '=', True)]])
            jobs = request.env['hr.job'].sudo().search(job_domain) if job_domain else request.env['hr.job'].sudo()
            if not jobs:
                return _http_err('No job positions match the provided job filter')
            employee_domain.append(('job_id', 'in', jobs.ids))

        Employee = request.env['hr.employee'].sudo()
        employees = Employee.search(employee_domain) if employee_domain else Employee.search([])
        if not employees:
            return _http_err('No employees found for the provided filters')
        employee_ids = employees.ids

        Availability = request.env['employee.calendar.available'].sudo()
        availability_domain = [
            ('employee_id', 'in', employee_ids),
            ('available_datetime_start', '>=', day_start_str),
            ('available_datetime_end', '<=', day_end_str),
        ]
        roster_records = Availability.search_read(
            availability_domain,
            ['employee_id', 'available_datetime_start', 'available_datetime_end', 'off_day']
        )

        roster_map = defaultdict(list)
        for rec in roster_records:
            emp_id = rec['employee_id'][0]
            start_raw = rec['available_datetime_start']
            end_raw = rec['available_datetime_end']
            if isinstance(start_raw, str):
                start_dt = datetime.strptime(start_raw, DATETIME_FMT)
            else:
                start_dt = fields.Datetime.to_datetime(start_raw)
            if isinstance(end_raw, str):
                end_dt = datetime.strptime(end_raw, DATETIME_FMT)
            else:
                end_dt = fields.Datetime.to_datetime(end_raw)
            roster_map[emp_id].append({
                'start': start_dt,
                'end': end_dt,
                'off_day': rec.get('off_day', False),
            })

        busy_map = self._get_busy_windows_for_employees(
            employee_ids, day_start_str, day_end_str,
            branch_company=branch_company,
            include_wellness_bookings=False,
        ) if not roster_only and employee_ids else defaultdict(list)

        result = {}
        for emp_id in employee_ids:
            slots = roster_map.get(emp_id, [])
            if not roster_only:
                slots = _subtract_busy(slots, busy_map.get(emp_id, []))
            result[emp_id] = _group_slots(slots)

        payload = {
            'success': True,
            'start_date': str(start_date),
            'end_date': str(end_date),
            'days': days,
            'roster_only': roster_only,
            'slots_by_employee': result,
        }
        return request.make_json_response(payload, status=200)

    @http.route('/amore/api/employee_availability', type='json', auth='none', methods=['POST'], csrf=False)
    def set_employee_availability(self, **data):
        """
        Create one or more employee availability records.

        Expected JSON body:
        {
            "data": [
                {
                    "employee_id": 12,
                    "roster": [
                        {
                            "date": "2025-10-16",
                            "timestart": "09:00",
                            "timeend": "18:00",
                            "dayoff": false
                        },
                        {
                            "date": "2025-10-17",
                            "dayoff": true
                        }
                    ]
                },
                {
                    "employee_id": 13,
                    "roster": [
                        {
                            "date": "2025-10-16",
                            "timestart": "09:00",
                            "timeend": "18:00",
                            "dayoff": false
                        }
                    ]
                }
            ]
        }
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=err.get('code', 401))
        
        kw = self._parse_json_data()

        def _parse_bool(val):
            if val is True or val is False:
                return bool(val)
            if val is None:
                return False
            s = str(val).strip().lower()
            return s in ('1', 'true', 't', 'yes', 'y')

        def _normalize_time(tval):
            if not tval:
                return None
            tval = str(tval).strip()
            # Accept HH:MM; append seconds if missing
            if len(tval) == 5 and tval.count(':') == 1:
                return f"{tval}:00"
            return tval

        payload_data = kw.get('data')
        if not payload_data:
            return self._error_response('Missing "data" array in request body')
        if not isinstance(payload_data, (list, tuple)):
            return self._error_response('"data" must be an array of objects')

        Availability = request.env['employee.calendar.available'].sudo()
        results = []
        errors = []
        skipped_dayoff = 0
        skipped_unchanged = 0
        updated_count = 0

        for emp_idx, item in enumerate(payload_data, start=1):
            employee_id = item.get('employee_id')
            roster_list = item.get('roster')
            try:
                try:
                    employee_id_int = int(employee_id)
                except (TypeError, ValueError):
                    raise ValueError('employee_id must be an integer')
                employee = request.env['hr.employee'].sudo().search([('barcode', '=', employee_id_int)], limit=1)
                if not employee:
                    raise ValueError('Employee not found')
                if not isinstance(roster_list, (list, tuple)):
                    raise ValueError('roster must be an array')
            except Exception as e:
                errors.append({
                    'index': emp_idx,
                    'employee_id': employee_id,
                    'error': str(e),
                })
                continue

            for row_idx, roster in enumerate(roster_list, start=1):
                try:
                    date_str = (roster.get('date') or '').strip()
                    time_start = _normalize_time(roster.get('timestart'))
                    time_end = _normalize_time(roster.get('timeend'))
                    is_dayoff = _parse_bool(roster.get('dayoff'))

                    if not date_str:
                        raise ValueError('date is required (YYYY-MM-DD)')
                    try:
                        datetime.strptime(date_str, '%Y-%m-%d')
                    except ValueError:
                        raise ValueError('date must be in format YYYY-MM-DD')

                    # If dayoff=true, do not create any roster.
                    if is_dayoff:
                        skipped_dayoff += 1
                        continue

                    if not time_start:
                        raise ValueError('timestart is required when dayoff is false')
                    if not time_end:
                        raise ValueError('timeend is required when dayoff is false')
                    start_dt_str = f"{date_str} {time_start}"
                    end_dt_str = f"{date_str} {time_end}"

                    start_dt = datetime.strptime(start_dt_str, '%Y-%m-%d %H:%M:%S')
                    end_dt = datetime.strptime(end_dt_str, '%Y-%m-%d %H:%M:%S')
                    if start_dt > end_dt:
                        raise ValueError('End time must be AFTER start time')

                    day_start_str = f"{date_str} 00:00:00"
                    day_end_str = f"{date_str} 23:59:59"
                    existing = Availability.search([
                        ('employee_id', '=', employee.id),
                        ('available_datetime_start', '>=', day_start_str),
                        ('available_datetime_start', '<=', day_end_str),
                    ], order='id desc', limit=1)

                    if existing:
                        existing_start = fields.Datetime.to_string(existing.available_datetime_start)
                        existing_end = fields.Datetime.to_string(existing.available_datetime_end)
                        if existing_start == start_dt_str and existing_end == end_dt_str and not existing.off_day:
                            skipped_unchanged += 1
                            continue

                        existing.write({
                            'available_datetime_start': start_dt_str,
                            'available_datetime_end': end_dt_str,
                            'off_day': False,
                        })
                        updated_count += 1
                        results.append({
                            'availability_id': existing.id,
                            'employee_id': employee.id,
                            'date': date_str,
                            'start': start_dt_str,
                            'end': end_dt_str,
                            'dayoff': False,
                            'action': 'updated',
                        })
                    else:
                        rec = Availability.create({
                            'employee_id': employee.id,
                            'available_datetime_start': start_dt_str,
                            'available_datetime_end': end_dt_str,
                            'off_day': False,
                        })
                        results.append({
                            'availability_id': rec.id,
                            'employee_id': employee.id,
                            'date': date_str,
                            'start': start_dt_str,
                            'end': end_dt_str,
                            'dayoff': False,
                            'action': 'created',
                        })
                except Exception as e:
                    errors.append({
                        'index': emp_idx,
                        'row_index': row_idx,
                        'employee_id': employee_id,
                        'error': str(e),
                    })

        status = 207 if errors else 201  # 207 = Multi-Status (partial success)
        return {
            'success': len(errors) == 0,
            'created_count': len([r for r in results if r.get('action') == 'created']),
            'updated_count': updated_count,
            'processed_count': len(results),
            'skipped_dayoff_count': skipped_dayoff,
            'skipped_unchanged_count': skipped_unchanged,
            'failed_count': len(errors),
            'errors': errors,
        }

    @http.route('/amore/api/wellness/therapist_timeslots', type='http', auth='none', methods=['GET'], csrf=False)
    def get_wellness_therapist_timeslots(self, **kw):
        """
        Return available timeslots for a therapist on a given date for a service type.

        Availability considers: roster (employee.calendar.available), class.schedule,
        trainer.booking, and service.booking (wellness), then slices by treatment duration.

        Params:
        - service_type: (required) product.activity.type code (determines duration).
        - therapist_id: (required) hr.employee id (therapist).
        - date: (required) YYYY-MM-DD.
        - branch_code: (optional) company_registry to restrict therapist branch (same as branch_list).
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=401)

        DATETIME_FMT = '%Y-%m-%d %H:%M:%S'
        DATE_FMT = '%Y-%m-%d'

        service_type_id_raw = kw.get('service_type')
        therapist_id_raw = kw.get('therapist_id')
        date_str = (kw.get('date') or '').strip()
        branch_code_param = (kw.get('branch_code') or '').strip()

        if not service_type_id_raw:
            return request.make_json_response(
                self._error_response('service_type is required'), status=400)
        if not therapist_id_raw:
            return request.make_json_response(
                self._error_response('therapist_id is required'), status=400)
        if not date_str:
            return request.make_json_response(
                self._error_response('date is required (YYYY-MM-DD)'), status=400)

    
        service_type_code = str(service_type_id_raw).strip()
    
        if not service_type_code:
            return request.make_json_response(
                self._error_response('service_type_id must be a valid service type code'), status=400)
        try:
            therapist_id = int(therapist_id_raw)
        except (TypeError, ValueError):
            return request.make_json_response(
                self._error_response('therapist_id must be an integer'), status=400)
        try:
            booking_date = datetime.strptime(date_str, DATE_FMT).date()
        except ValueError:
            return request.make_json_response(
                self._error_response('date must be in format YYYY-MM-DD'), status=400)

        # Resolve service type and duration (duration is in hours on product.activity.type)
        ActivityType = request.env['product.activity.type'].sudo()
        service_type = ActivityType.search([('code', '=', service_type_code)], limit=1)
        if not service_type.exists():
            return request.make_json_response(
                self._error_response('Service type not found'), status=404)
        duration_hours = service_type.duration or 0
        if duration_hours <= 0:
            return request.make_json_response(
                self._error_response('Service type has no duration configured'), status=400)

        # Resolve branch (optional) and therapist
        branch_company = None
        if branch_code_param:
            branch_company = request.env['res.company'].sudo().search(
                [('company_registry', '=', branch_code_param)], limit=1
            )
            if not branch_company:
                return request.make_json_response(
                    self._error_response('branch_code not found'), status=404)
        employee_domain = [('id', '=', therapist_id)]
        if branch_company:
            employee_domain.append(('company_id', '=', branch_company.id))
        therapist = request.env['hr.employee'].sudo().search(employee_domain, limit=1)
        if not therapist:
            return request.make_json_response(
                self._error_response('Therapist not found'), status=404)

        day_start_str = f"{booking_date} 00:00:00"
        day_end_str = f"{booking_date} 23:59:59"

        # Roster: available windows for this therapist on this day (exclude off_day = full day off)
        Availability = request.env['employee.calendar.available'].sudo()
        roster_domain = [
            ('employee_id', '=', therapist_id),
            ('available_datetime_start', '<=', day_end_str),
            ('available_datetime_end', '>=', day_start_str),
            ('off_day', '=', False),
        ]
        roster_records = Availability.search_read(
            roster_domain,
            ['available_datetime_start', 'available_datetime_end']
        )
        def _to_dt(val):
            if val is None:
                return None
            if hasattr(val, 'date'):
                return val
            s = str(val).strip()[:19]
            return datetime.strptime(s, DATETIME_FMT)

        day_start_dt = datetime.strptime(day_start_str, DATETIME_FMT)
        day_end_dt = datetime.strptime(day_end_str, DATETIME_FMT)
        roster_slots = []
        for rec in roster_records:
            start_dt = _to_dt(rec['available_datetime_start'])
            end_dt = _to_dt(rec['available_datetime_end'])
            if not start_dt or not end_dt:
                continue
            window_start = max(start_dt, day_start_dt)
            window_end = min(end_dt, day_end_dt)
            if window_end > window_start:
                roster_slots.append({'start': window_start, 'end': window_end})

        # Busy windows: class.schedule + trainer.booking (shared helper) and service.booking (wellness)
        schedule_and_trainer_busy = self._get_busy_windows_for_employees(
            [therapist_id], day_start_str, day_end_str,
            branch_company=branch_company,
            include_wellness_bookings=False,
        )
        wellness_busy = []
        ServiceBooking = request.env['service.booking'].sudo()
        svc_domain = [
            ('therapist_id', '=', therapist_id),
            ('state', 'not in', ['waiting_list', 'cancelled']),
            ('datetime_start', '<=', day_end_str),
            ('datetime_end', '>=', day_start_str),
        ]
        svc_bookings = ServiceBooking.search_read(
            svc_domain,
            ['datetime_start', 'datetime_end']
        )
        for rec in svc_bookings:
            start_dt = _to_dt(rec['datetime_start'])
            end_dt = _to_dt(rec['datetime_end'])
            if start_dt and end_dt:
                wellness_busy.append((start_dt, end_dt))
        busy_windows = schedule_and_trainer_busy.get(therapist_id, []) + wellness_busy

        # Subtract busy from roster (same pattern as get_employee_availability)
        def _subtract_busy(slots, busy_list):
            if not busy_list:
                return slots
            busy_sorted = sorted(busy_list, key=lambda p: p[0])
            remaining = []
            for slot in slots:
                fragments = [(slot['start'], slot['end'])]
                for busy_start, busy_end in busy_sorted:
                    updated = []
                    for frag_start, frag_end in fragments:
                        if busy_end <= frag_start or busy_start >= frag_end:
                            updated.append((frag_start, frag_end))
                            continue
                        if busy_start > frag_start:
                            updated.append((frag_start, busy_start))
                        if busy_end < frag_end:
                            updated.append((busy_end, frag_end))
                    fragments = [(fs, fe) for fs, fe in updated if fe > fs]
                for frag_start, frag_end in fragments:
                    remaining.append({'start': frag_start, 'end': frag_end})
            return remaining

        free_windows = _subtract_busy(roster_slots, busy_windows)

        # Timezone for ISO output (company/branch or user tz, else UTC)
        try:
            import pytz
            tz_name = (therapist.company_id and therapist.company_id.tz) or request.env.user.tz or request.env.company.tz or 'UTC'
            tz = pytz.timezone(str(tz_name))
        except Exception:
            tz = pytz.UTC

        def _to_iso_with_tz(dt_naive):
            if dt_naive.tzinfo:
                dt_utc = dt_naive.astimezone(pytz.UTC)
            else:
                dt_utc = pytz.UTC.localize(dt_naive)
            return dt_utc.astimezone(tz).isoformat()

        # Slice free windows into slots of duration_hours (each slot = one bookable duration range)
        slot_delta = timedelta(hours=duration_hours)
        timeslots = []
        for win in free_windows:
            slot_start = win['start']
            win_end = win['end']
            # Only include a slot if the full duration fits in the window
            while slot_start + slot_delta <= win_end:
                slot_end = slot_start + slot_delta
                timeslots.append({
                    'start': _to_iso_with_tz(slot_start),
                    'end': _to_iso_with_tz(slot_end),
                })
                # Next slot starts at the end of this one (step by duration)
                slot_start = slot_end

        payload = {
            'success': True,
            'therapist_id': therapist_id,
            'service_type': service_type.code,
            'duration_hours': duration_hours,
            'tz': tz.zone,
            'timeslots': timeslots,
        }
        return request.make_json_response(payload, status=200)

    @http.route('/amore/api/create_employee', type='json', auth='none', methods=['POST'], csrf=False)
    def create_employee(self, **data):
        """
        Create a new employee from branch code, department code, job code, and barcode.

        Expected JSON body:
            {
                "name": "Thaw Bo Bo",
                "company_id": "BJ",
                "short_code": "Bobo",
                "department_desc": "Fitness",
                "department_code": "FIT",
                "job_code": "CLR",
                "job_description": "Cleaner",
                "barcode": 3340
            }

        - company_id: branch code (res.company.company_registry). If not found, request is rejected.
        - department_code / department_desc: hr.department looked up by code for this company; created if missing.
        - job_code / job_description: hr.job looked up by code (cross-company); created if missing.
        - barcode: assigned to employee barcode (Staff ID).
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=err.get('code', 401))
        
        kw = self._parse_json_data()

        # Required fields
        if not kw.get('name'):
            return self._error_response('name is required')
        branch_code = kw.get('company_id')
        if not branch_code:
            return self._error_response('company_id is required')

        # Resolve company by company_registry (branch code)
        company = request.env['res.company'].sudo().search(
            [('company_registry', '=', str(branch_code).strip())], limit=1
        )
        if not company:
            return self._error_response('Company not found for branch code: %s' % branch_code)

        # Default working time calendar (resource.resource.calendar_id is required)
        resource_calendar = company.resource_calendar_id
        if not resource_calendar:
            resource_calendar = request.env['resource.calendar'].sudo().search([], limit=1)
        if not resource_calendar:
            return self._error_response(
                'No working time calendar found. Please create a resource calendar in Settings.'
            )

        # Build employee payload
        employee_data = {
            'name': kw.get('name').strip(),
            'company_id': company.id,
            'active': kw.get('active', True),
            'resource_calendar_id': resource_calendar.id,
        }
        if kw.get('short_code') is not None:
            employee_data['short_code'] = str(kw.get('short_code')).strip() or False

        # Department: by code on this company; create if not found
        department_code = kw.get('department_code')
        if department_code:
            department_code = str(department_code).strip()
            department = request.env['hr.department'].sudo().search([
                ('code', '=', department_code),
                ('company_id', '=', company.id),
            ], limit=1)
            if not department:
                department_vals = {
                    'name': (kw.get('department_desc') or department_code).strip(),
                    'code': department_code,
                    'company_id': company.id,
                }
                department = request.env['hr.department'].sudo().create(department_vals)
            employee_data['department_id'] = department.id

        # Job: by code (cross-company); create if not found
        job_code = kw.get('job_code')
        if job_code:
            job_code = str(job_code).strip()
            job = request.env['hr.job'].sudo().search([('code', '=', job_code)], limit=1)
            if not job:
                job_vals = {
                    'name': (kw.get('job_description') or job_code).strip(),
                    'code': job_code,
                }
                job = request.env['hr.job'].sudo().create(job_vals)
            employee_data['job_id'] = job.id

        # Barcode (Staff ID)
        if kw.get('barcode') is not None:
            barcode_val = kw.get('barcode')
            employee_data['barcode'] = str(barcode_val).strip() if barcode_val else False

        # Barcode (Staff ID) uniqueness
        if employee_data.get('barcode'):
            existing = request.env['hr.employee'].sudo().search(
                [('barcode', '=', employee_data['barcode'])], limit=1
            )
            if existing:
                return self._error_response('Staff ID already exist')

        try:
            employee = request.env['hr.employee'].sudo().create(employee_data)
            return {
                'success': True,
                'employee_id': employee.id,
                'message': 'Employee created successfully',
                'employee': {
                    'id': employee.id,
                    'name': employee.name,
                    'short_code': employee.short_code,
                    'barcode': employee.barcode,
                    'company_id': employee.company_id.id,
                    'company_name': employee.company_id.name,
                    'company_registry': employee.company_id.company_registry if employee.company_id else None,
                    'department_id': employee.department_id.id if employee.department_id else None,
                    'department_name': employee.department_id.name if employee.department_id else None,
                    'department_code': employee.department_id.code if employee.department_id else None,
                    'job_id': employee.job_id.id if employee.job_id else None,
                    'job_name': employee.job_id.name if employee.job_id else None,
                    'job_code': employee.job_id.code if employee.job_id else None,
                    'active': employee.active,
                }
            }
        except psycopg2.IntegrityError as e:
            _logger.error("Error creating employee: %s", str(e))
            request.env.cr.rollback()
            if 'hr_employee_barcode_uniq' in str(e) or 'barcode' in str(e).lower():
                return self._error_response('Staff ID already exist')
            return self._error_response('Failed to create employee: %s' % str(e))
        except Exception as e:
            _logger.error("Error creating employee: %s", str(e))
            request.env.cr.rollback()
            return self._error_response('Failed to create employee: %s' % str(e))

    @http.route('/amore/api/get_employee', type='http', auth='none', methods=['GET'], csrf=False)
    def get_employee(self, **kw):
        """
        Get employee details by employee_id.

        Params:
        - employee_id: required integer. The ID of the employee to retrieve.
        """
        err = self._check_api_key()
        if err:
            return request.make_json_response(err, status=err.get('code', 401))

        # Validate employee_id parameter
        employee_id = kw.get('employee_id')
        if not employee_id:
            return request.make_json_response(
                self._error_response('employee_id is required'),
                status=400,
            )

        try:
            employee_id = int(employee_id)
        except (TypeError, ValueError):
            return request.make_json_response(
                self._error_response('employee_id must be an integer'),
                status=400,
            )

        # Search for employee
        employee = request.env['hr.employee'].sudo().search([('barcode', '=', employee_id)], limit=1)
        if not employee:
            return request.make_json_response(
                self._error_response('Employee not found'),
                status=404,
            )

        # Prepare comprehensive employee data
        employee_data = {
            'id': employee.id,
            'name': employee.name,
            'active': employee.active,
            'employee_type': employee.employee_type,
            'barcode': employee.barcode,
            'pin': employee.pin,
            'color': employee.color,
            'tz': employee.tz or None,
            'work_email': employee.work_email or None,
            'work_phone': employee.work_phone or None,
            'mobile_phone': employee.mobile_phone or None,
            'gender': employee.gender or None,
            'marital': employee.marital or None,
            'birthday': str(employee.birthday) if employee.birthday else None,
            'country_id': employee.country_id.id if employee.country_id else None,
            'country_name': employee.country_id.name if employee.country_id else None,
            'country_of_birth': employee.country_of_birth.id if employee.country_of_birth else None,
            'country_of_birth_name': employee.country_of_birth.name if employee.country_of_birth else None,
            'place_of_birth': employee.place_of_birth or None,
            'identification_id': employee.identification_id or None,
            'passport_id': employee.passport_id or None,
            'ssnid': employee.ssnid or None,
            'sinid': employee.sinid or None,
            'visa_no': employee.visa_no or None,
            'visa_expire': str(employee.visa_expire) if employee.visa_expire else None,
            'permit_no': employee.permit_no or None,
            'work_permit_expiration_date': str(employee.work_permit_expiration_date) if employee.work_permit_expiration_date else None,
            'spouse_complete_name': employee.spouse_complete_name or None,
            'spouse_birthdate': str(employee.spouse_birthdate) if employee.spouse_birthdate else None,
            'children': employee.children or 0,
            'emergency_contact': employee.emergency_contact or None,
            'emergency_phone': employee.emergency_phone or None,
            'certificate': employee.certificate or None,
            'study_field': employee.study_field or None,
            'study_school': employee.study_school or None,
            'additional_note': employee.additional_note or None,
            'notes': employee.notes or None,
            'company_id': employee.company_id.id if employee.company_id else None,
            'company_name': employee.company_id.name if employee.company_id else None,
            'company_registry': employee.company_id.company_registry if employee.company_id else None,
            'department_id': employee.department_id.id if employee.department_id else None,
            'department_name': employee.department_id.name if employee.department_id else None,
            'job_id': employee.job_id.id if employee.job_id else None,
            'job_name': employee.job_id.name if employee.job_id else None,
            'parent_id': employee.parent_id.id if employee.parent_id else None,
            'parent_name': employee.parent_id.name if employee.parent_id else None,
            'coach_id': employee.coach_id.id if employee.coach_id else None,
            'coach_name': employee.coach_id.name if employee.coach_id else None,
            'resource_calendar_id': employee.resource_calendar_id.id if employee.resource_calendar_id else None,
            'resource_calendar_name': employee.resource_calendar_id.name if employee.resource_calendar_id else None,
            'work_location_id': employee.work_location_id.id if employee.work_location_id else None,
            'work_location_name': employee.work_location_id.name if employee.work_location_id else None,
            'category_ids': [{'id': cat.id, 'name': cat.name} for cat in employee.category_ids] if employee.category_ids else [],
            'user_id': employee.user_id.id if employee.user_id else None,
            'user_name': employee.user_id.name if employee.user_id else None,
            'create_date': str(employee.create_date) if employee.create_date else None,
            'write_date': str(employee.write_date) if employee.write_date else None,
        }

        return request.make_json_response(
            {
                'success': True,
                'employee': employee_data,
            },
            status=200,
        )
