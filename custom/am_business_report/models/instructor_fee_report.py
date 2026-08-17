# -*- coding: utf-8 -*-

from odoo import api, fields, models
from datetime import date as dt_date, datetime, time, timedelta


class InstructorFeeReport(models.Model):
    _name = 'am.instructor.fee.report'
    _description = 'Instructor Fee Report (Monthly)'
    _order = 'report_month desc, company_id'

    name = fields.Char(string='Name', compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', string='Branch', required=True, index=True)
    report_month = fields.Date(
        string='Month',
        required=True,
        index=True,
        help='First day of the month this report covers.'
    )

    date_start = fields.Date(string='Period Start', readonly=True)
    date_end = fields.Date(string='Period End', readonly=True)

    generated_on = fields.Datetime(string='Generated On', readonly=True, default=fields.Datetime.now)
    state = fields.Selection(
        [('draft', 'Draft'), ('generated', 'Generated')],
        string='Status',
        default='draft',
        readonly=True,
    )

    line_ids = fields.One2many(
        'am.instructor.fee.report.line',
        'report_id',
        string='Lines',
        readonly=True,
    )

    _sql_constraints = [
        (
            'am_instructor_fee_report_uniq_month_company',
            'unique(report_month, company_id)',
            'A report already exists for this month and branch.',
        ),
    ]

    @api.depends('company_id', 'report_month')
    def _compute_name(self):
        for rec in self:
            if rec.company_id and rec.report_month:
                rec.name = f'{rec.company_id.name} - {rec.report_month.strftime("%Y-%m")}'
            else:
                rec.name = False

    @api.model
    def _get_fee_report_settings(self):
        icp = self.env['ir.config_parameter'].sudo()

        lateness_threshold_minutes = int(
            icp.get_param('am_instructor_fee_report.lateness_threshold_minutes', '10') or 10
        )
        full_attendance_extra_amount = float(
            icp.get_param('am_instructor_fee_report.full_attendance_extra_amount', '5.0') or 5.0
        )
        duration_extra_threshold_minutes = int(
            icp.get_param('am_instructor_fee_report.duration_extra_threshold_minutes', '60') or 60
        )
        duration_extra_amount = float(
            icp.get_param('am_instructor_fee_report.duration_extra_amount', '15.0') or 15.0
        )
        return {
            'lateness_threshold_minutes': lateness_threshold_minutes,
            'full_attendance_extra_amount': full_attendance_extra_amount,
            'duration_extra_threshold_minutes': duration_extra_threshold_minutes,
            'duration_extra_amount': duration_extra_amount,
        }

    @api.model
    def _get_prev_month_range(self):
        today = fields.Date.context_today(self)
        first_this_month = dt_date(today.year, today.month, 1)
        prev_month_last_day = first_this_month - timedelta(days=1)
        first_prev_month = dt_date(prev_month_last_day.year, prev_month_last_day.month, 1)

        # Use datetime bounds (server timezone, naive) for filtering `class.schedule.start_datetime`.
        start_dt = datetime.combine(first_prev_month, time.min)
        end_dt = datetime.combine(first_this_month, time.min)
        return {
            'report_month': first_prev_month,
            'date_start': first_prev_month,
            'date_end': first_this_month - timedelta(days=1),
            'start_datetime': start_dt,
            'end_datetime': end_dt,
        }

    @api.model
    def _get_paid_instructor(self, schedule):
        # Replacement instructor gets the base fee when replacement_instructor_id is set.
        return schedule.replacement_instructor_id or schedule.instructor_id

    @api.model
    def _compute_line_fees(self, schedule, settings):
        """
        Fee rules:
        - If instructor check-in is missing on a completed schedule: all fees are 0.
        - Base fee always comes from paid instructor's `instructor_base_fee`.
        - Late if check-in is > start_datetime + lateness_threshold_minutes.
          Late => deduct full-attendance extra amount (base - extra).
          On-time => add full-attendance extra amount (base + extra).
        - Duration extra: if (end - start) > duration_extra_threshold_minutes => add flat duration_extra_amount.
        """
        checkin_time = schedule.instructor_checkin_time
        if not checkin_time:
            return {
                'base_fee': 0.0,
                'lateness_adjustment_fee': 0.0,
                'duration_extra_fee': 0.0,
                'total_fee': 0.0,
                'lateness_status': 'no_checkin',
            }

        paid_instructor = self._get_paid_instructor(schedule)
        base_fee = paid_instructor.instructor_base_fee if paid_instructor else 0.0

        lateness_threshold = timedelta(minutes=settings['lateness_threshold_minutes'])
        late = checkin_time > (schedule.start_datetime + lateness_threshold)

        full_extra = settings['full_attendance_extra_amount']
        lateness_adjustment_fee = (-full_extra) if late else full_extra
        lateness_status = 'late' if late else 'perf'

        duration_extra_fee = 0.0
        if schedule.start_datetime and schedule.end_datetime:
            duration_minutes = (schedule.end_datetime - schedule.start_datetime).total_seconds() / 60.0
            if duration_minutes > settings['duration_extra_threshold_minutes']:
                duration_extra_fee = settings['duration_extra_amount']

        total_fee = base_fee + lateness_adjustment_fee + duration_extra_fee
        return {
            'base_fee': base_fee,
            'lateness_adjustment_fee': lateness_adjustment_fee,
            'duration_extra_fee': duration_extra_fee,
            'total_fee': total_fee,
            'lateness_status': lateness_status,
        }

    @api.model
    def cron_generate_instructor_fee_reports(self):
        """
        Monthly generation.
        - Generates the report for the previous month
        - One header per branch (company)
        - One line per completed class.schedule session
        - Idempotent: deletes existing lines for the header before recreating
        """
        # Only run generation on the last day of the month (requirement: generate at month-end).
        today = fields.Date.context_today(self)
        first_this_month = dt_date(today.year, today.month, 1)
        first_next_month = (first_this_month.replace(day=28) + timedelta(days=4)).replace(day=1)
        last_day_of_month = first_next_month - timedelta(days=1)
        # if today != last_day_of_month:
        #     return True

        settings = self._get_fee_report_settings()
        range_info = self._get_prev_month_range()

        # Fetch completed schedules for the month.
        schedule_domain = [
            ('state', '=', 'completed'),
            ('start_datetime', '>=', range_info['start_datetime']),
            ('start_datetime', '<', range_info['end_datetime']),
            ('company_id', '!=', False),
        ]
        schedules = self.env['class.schedule'].sudo().search(schedule_domain)
        if not schedules:
            return True

        # Group schedules by company for one header per branch.
        schedules_by_company = {}
        for sch in schedules:
            schedules_by_company.setdefault(sch.company_id.id, []).append(sch.id)
        schedules_ids_by_company = {
            company_id: self.env['class.schedule'].browse(ids)
            for company_id, ids in schedules_by_company.items()
        }

        for company_id, company_schedules in schedules_ids_by_company.items():
            header = self.search(
                [
                    ('company_id', '=', company_id),
                    ('report_month', '=', range_info['report_month']),
                ],
                limit=1,
            )
            if not header:
                header = self.create(
                    {
                        'company_id': company_id,
                        'report_month': range_info['report_month'],
                        'date_start': range_info['date_start'],
                        'date_end': range_info['date_end'],
                        'state': 'draft',
                    }
                )

            # Idempotency: remove old lines.
            if header.line_ids:
                header.line_ids.unlink()

            schedule_ids = company_schedules.ids
            attendance_counts = {}
            if schedule_ids:
                booking_domain = [
                    ('class_schedule_id', 'in', schedule_ids),
                    ('state', 'in', ['attended', 'show_up']),
                ]
                rows = self.env['class.booking'].sudo().read_group(
                    booking_domain,
                    ['id:count'],
                    ['class_schedule_id'],
                )
                for row in rows:
                    schedule_id = row.get('class_schedule_id') and row['class_schedule_id'][0] or False
                    count = row.get('id_count') or row.get('__count') or 0
                    if schedule_id:
                        attendance_counts[schedule_id] = count

            line_vals_list = []
            for schedule in company_schedules:
                paid_instructor = self._get_paid_instructor(schedule)
                fee_vals = self._compute_line_fees(schedule, settings)
                attendance_count = attendance_counts.get(schedule.id, 0)

                line_vals_list.append(
                    {
                        'report_id': header.id,
                        'class_schedule_id': schedule.id,
                        'instructor_id': paid_instructor.id if paid_instructor else False,
                        'instructor_emp_id': paid_instructor.barcode if paid_instructor else False,
                        'class_date': fields.Date.to_date(schedule.start_datetime) if schedule.start_datetime else False,
                        'start_datetime': schedule.start_datetime,
                        'end_datetime': schedule.end_datetime,
                        'class_code': schedule.class_id.code if schedule.class_id else False,
                        'instructor_checkin_time': schedule.instructor_checkin_time,
                        'attendance_count': attendance_count,
                        'base_fee': fee_vals['base_fee'],
                        'lateness_adjustment_fee': fee_vals['lateness_adjustment_fee'],
                        'duration_extra_fee': fee_vals['duration_extra_fee'],
                        'total_fee': fee_vals['total_fee'],
                        'lateness_status': fee_vals['lateness_status'],
                        'sessions_qty': 1,
                    }
                )

            if line_vals_list:
                self.env['am.instructor.fee.report.line'].sudo().create(line_vals_list)

            header.write({'state': 'generated', 'generated_on': fields.Datetime.now()})

        return True


class InstructorFeeReportLine(models.Model):
    _name = 'am.instructor.fee.report.line'
    _description = 'Instructor Fee Report Line'
    _order = 'class_date desc, start_datetime desc, id desc'

    report_id = fields.Many2one('am.instructor.fee.report', string='Report', required=True, ondelete='cascade', index=True)
    report_month = fields.Date(related='report_id.report_month', store=True, readonly=True, index=True)
    company_id = fields.Many2one(related='report_id.company_id', store=True, readonly=True)
    company_branch_code = fields.Char(
        string='Branch Code',
        related='company_id.company_registry',
        readonly=True,
    )

    class_schedule_id = fields.Many2one('class.schedule', string='Class Schedule', readonly=True, index=True)

    instructor_id = fields.Many2one('hr.employee', string='Instructor', readonly=True)
    instructor_emp_id = fields.Char(string='Emp ID', readonly=True)

    instructor_name = fields.Char(related='instructor_id.name', store=True, readonly=True)

    class_date = fields.Date(string='Date', readonly=True, index=True)
    start_datetime = fields.Datetime(string='Start Datetime', readonly=True)
    end_datetime = fields.Datetime(string='End Datetime', readonly=True)
    start_time_display = fields.Char(string='Start Time', compute='_compute_time_display_fields')
    end_time_display = fields.Char(string='End Time', compute='_compute_time_display_fields')
    class_code = fields.Char(string='Class Code', readonly=True)

    instructor_checkin_time = fields.Datetime(string='Instructor Check-In', readonly=True)
    checkin_time_display = fields.Char(string='Check-in Time', compute='_compute_time_display_fields')

    lateness_status = fields.Selection(
        [
            ('perf', 'Perf'),
            ('late', 'Late'),
            ('no_checkin', 'No Check-in'),
        ],
        string='Perf/Late',
        readonly=True,
    )

    attendance_count = fields.Integer(string='Attendance', readonly=True)

    currency_id = fields.Many2one(related='company_id.currency_id', store=True, readonly=True)

    base_fee = fields.Monetary(string='Base Fee', readonly=True, currency_field='currency_id')
    lateness_adjustment_fee = fields.Monetary(string='Late/On-Time Adj.', readonly=True, currency_field='currency_id')
    duration_extra_fee = fields.Monetary(string='>1h Extra', readonly=True, currency_field='currency_id')
    total_fee = fields.Monetary(string='Total Amount', readonly=True, currency_field='currency_id')

    sessions_qty = fields.Integer(string='Sessions', readonly=True, default=1)

    @api.depends('start_datetime', 'end_datetime', 'instructor_checkin_time')
    def _compute_time_display_fields(self):
        for rec in self:
            rec.start_time_display = rec._format_time_only(rec.start_datetime)
            rec.end_time_display = rec._format_time_only(rec.end_datetime)
            rec.checkin_time_display = rec._format_time_only(rec.instructor_checkin_time)

    def _format_time_only(self, dt_value):
        if not dt_value:
            return ''
        dt_local = fields.Datetime.context_timestamp(self, dt_value)
        return dt_local.strftime('%H:%M')
