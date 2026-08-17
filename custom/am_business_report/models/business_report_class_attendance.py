from odoo import fields, models, tools, api
from odoo.exceptions import AccessError
from datetime import timedelta

# Number of days to look back for attendance records
ATTENDANCE_LOOKBACK_DAYS = 180


class BusinessReportClassAttendance(models.Model):
    _name = 'business.report.class.attendance'
    _description = 'Business Report Class Attendance'
    _auto = False

    master_schedule_id = fields.Many2one('master.schedule', string='Master Schedule', readonly=True)
    class_schedule_id = fields.Many2one('class.schedule', string='Class Schedule', readonly=True)
    class_id = fields.Many2one('fitness.class', string='Class', related='class_schedule_id.class_id', readonly=True)
    company_id = fields.Many2one('res.company', string='Branch', readonly=True)
    instructor_id = fields.Many2one('hr.employee', string='Instructor', readonly=True)
    instructor_name = fields.Char(string='Instructor Name', related='instructor_id.name', readonly=True)
    attendance_count = fields.Integer(string='Attendance', readonly=True)
    attendance_wk_1 = fields.Integer(string='Attendance - 1', readonly=True)
    attendance_wk_2 = fields.Integer(string='Attendance - 2', readonly=True)
    attendance_wk_3 = fields.Integer(string='Attendance - 3', readonly=True)
    attendance_wk_4 = fields.Integer(string='Attendance - 4', readonly=True)
    start_datetime = fields.Datetime(string='Date', readonly=True)
    end_datetime = fields.Datetime(string='End Date', readonly=True)
    # Date used for calendar positioning (ignores time of day so that classes
    # on the same day are grouped together independent of start time)
    class_date = fields.Date(string='Class Date', readonly=True)
    class_limit = fields.Integer(string='Class Limit', readonly=True)

    @api.model
    def get_class_attendance_settings(self):
        if not self.env.user.has_group('am_master.group_branch_manager'):
            raise AccessError('Only Branch Managers can view Branch Fitness Attendance.')

        icp = self.env['ir.config_parameter'].sudo()
        attention_type = icp.get_param(
            'am_business_report.class_attendance_attention_type',
            'percentage',
        )
        attention_value = icp.get_param(
            'am_business_report.class_attendance_attention_value',
            '10.0',
        )
        return {
            'attention_type': attention_type or 'percentage',
            'attention_value': attention_value if attention_value not in (None, False, '') else '10.0',
        }

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    cs.id as id,
                    cs.master_schedule_id as master_schedule_id,
                    cs.id as class_schedule_id,
                    cs.company_id as company_id,
                    cs.instructor_id as instructor_id,
                    COUNT(cb.id) FILTER (WHERE cb.state IN ('attended', 'show_up')) as attendance_count,
                    (
                        SELECT count(cb_1.id)
                        FROM class_booking cb_1
                        JOIN class_schedule cs_1 ON cb_1.class_schedule_id = cs_1.id
                        WHERE cs_1.master_schedule_id = cs.master_schedule_id
                        AND cs_1.start_datetime::date = (cs.start_datetime - interval '1 week')::date
                        AND cb_1.state IN ('attended', 'show_up')
                    ) as attendance_wk_1,
                    (
                        SELECT count(cb_2.id)
                        FROM class_booking cb_2
                        JOIN class_schedule cs_2 ON cb_2.class_schedule_id = cs_2.id
                        WHERE cs_2.master_schedule_id = cs.master_schedule_id
                        AND cs_2.start_datetime::date = (cs.start_datetime - interval '2 week')::date
                        AND cb_2.state IN ('attended', 'show_up')
                    ) as attendance_wk_2,
                    (
                        SELECT count(cb_3.id)
                        FROM class_booking cb_3
                        JOIN class_schedule cs_3 ON cb_3.class_schedule_id = cs_3.id
                        WHERE cs_3.master_schedule_id = cs.master_schedule_id
                        AND cs_3.start_datetime::date = (cs.start_datetime - interval '3 week')::date
                        AND cb_3.state IN ('attended', 'show_up')
                    ) as attendance_wk_3,
                    (
                        SELECT count(cb_4.id)
                        FROM class_booking cb_4
                        JOIN class_schedule cs_4 ON cb_4.class_schedule_id = cs_4.id
                        WHERE cs_4.master_schedule_id = cs.master_schedule_id
                        AND cs_4.start_datetime::date = (cs.start_datetime - interval '4 week')::date
                        AND cb_4.state IN ('attended', 'show_up')
                    ) as attendance_wk_4,
                    cs.start_datetime as start_datetime,
                    cs.end_datetime as end_datetime,
                    cs.start_datetime::date as class_date,
                    cs.class_limit as class_limit
                FROM
                    class_booking cb
                    JOIN class_schedule cs ON cb.class_schedule_id = cs.id
                WHERE
                    cs.state != 'cancelled'
                GROUP BY
                    cs.id,
                    cs.master_schedule_id,
                    cs.company_id,
                    cs.instructor_id,
                    cs.start_datetime,
                    cs.end_datetime,
                    cs.start_datetime::date,
                    cs.class_limit
            )
        """ % (self._table))

    @api.model
    def get_class_attendance_detail(self, class_schedule_id):
        """
        Return all attendance records for the same class (master schedule) for the past 3 months.

        - Uses master_schedule_id when available to group all related class schedules
        - Falls back to class_id when master_schedule_id is not set
        - Ignores instructor completely (no filter on instructor_id)
        """
        if not class_schedule_id:
            return []

        # Get the underlying class.schedule (sudo to avoid access issues, read-only)
        schedule = self.env['class.schedule'].sudo().browse(class_schedule_id)
        if not schedule or not schedule.exists():
            return []

        master_schedule_id = schedule.master_schedule_id.id
        class_id = schedule.class_id.id if schedule.class_id else False

        # Date range: past 3 months from today
        today = fields.Date.context_today(self)
        date_from = today - timedelta(days=90)

        # Build domain: same master_schedule (preferred) or same class_id, in date range
        domain = [
            ('class_date', '>=', date_from),
            ('class_date', '<=', today),
        ]

        if master_schedule_id:
            domain.append(('master_schedule_id', '=', master_schedule_id))
        elif class_id:
            domain.append(('class_id', '=', class_id))
        else:
            # If neither master_schedule nor class is available, nothing to show
            return []

        # No instructor filter here: we explicitly ignore instructor_id
        records = self.sudo().search(domain, order='class_date desc, start_datetime desc')
        return records.ids
