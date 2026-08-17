from odoo import fields, models, tools, api
from datetime import datetime, timedelta
import logging
_logger = logging.getLogger(__name__)

class BusinessReportInstructorAttendanceDetail(models.Model):
    _name = 'business.report.instructor.attendance.detail'
    _description = 'Business Report Instructor Attendance Detail'
    _auto = False
    _order = 'class_date desc, start_datetime'

    class_schedule_id = fields.Many2one('class.schedule', string='Class Schedule', readonly=True)
    master_schedule_id = fields.Many2one('master.schedule', string='Master Schedule', readonly=True)
    class_id = fields.Many2one('fitness.class', string='Class', readonly=True)
    company_id = fields.Many2one('res.company', string='Branch', readonly=True)
    instructor_id = fields.Many2one('hr.employee', string='Instructor', readonly=True)
    replacement_instructor_id = fields.Many2one('hr.employee', string='Replacement Instructor', readonly=True)
    instructor_name = fields.Char(string='Instructor Name', readonly=True)
    attendance_count = fields.Integer(string='No of Attendees', readonly=True)
    class_date = fields.Date(string='Date', readonly=True)
    start_datetime = fields.Datetime(string='Start Datetime', readonly=True)
    end_datetime = fields.Datetime(string='End Datetime', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    cs.id as id,
                    cs.id as class_schedule_id,
                    cs.master_schedule_id as master_schedule_id,
                    cs.class_id as class_id,
                    cs.company_id as company_id,
                    cs.instructor_id as instructor_id,
                    cs.replacement_instructor_id as replacement_instructor_id,
                    CASE 
                        WHEN cs.replacement_instructor_id IS NOT NULL THEN emp_rep.name
                        ELSE emp_main.name
                    END as instructor_name,
                    COUNT(cb.id) FILTER (WHERE cb.state IN ('attended', 'show_up')) as attendance_count,
                    cs.start_datetime::date as class_date,
                    cs.start_datetime as start_datetime,
                    cs.end_datetime as end_datetime
                FROM
                    class_schedule cs
                    LEFT JOIN class_booking cb ON cb.class_schedule_id = cs.id AND cb.state IN ('attended', 'show_up')
                    LEFT JOIN hr_employee emp_main ON emp_main.id = cs.instructor_id
                    LEFT JOIN hr_employee emp_rep ON emp_rep.id = cs.replacement_instructor_id
                WHERE
                    cs.class_id IS NOT NULL
                    AND cs.state IN ('completed')
                GROUP BY
                    cs.id,
                    cs.master_schedule_id,
                    cs.class_id,
                    cs.company_id,
                    cs.instructor_id,
                    cs.replacement_instructor_id,
                    emp_main.name,
                    emp_rep.name,
                    cs.start_datetime,
                    cs.end_datetime
            )
        """ % (self._table))

    @api.model
    def get_instructor_attendance_detail(self, class_schedule_id, instructor_id=None):
        """
        Get 3 months of attendance detail for all class schedules with the same master_schedule.
        Filters:
        - Same master_schedule_id
        - Within past 3 months from today (not from selected date)
        - Only show if the instructor (or replacement) matches the selected instructor
        - Skip if the instructor is not assigned for that week
        """
        if not class_schedule_id:
            return self.browse([])
        
        # Get the underlying class.schedule record (sudo, read-only)
        class_schedule = self.env['class.schedule'].sudo().browse(class_schedule_id)
        if not class_schedule or not class_schedule.exists():
            return self.browse([])
        
        master_schedule_id = class_schedule.master_schedule_id.id
        instructor_id = class_schedule.instructor_id.id

        # Determine the instructor to filter by
        # If replacement_instructor_id exists, use it; otherwise use instructor_id
        target_instructor_id = instructor_id

        
        if not target_instructor_id:
            return self.browse([])
        
        # Calculate date range: past 3 months from today
        today = fields.Date.today()
        date_from = today - timedelta(days=90)  # 3 months before today
        
        # Build domain
        # Show all class schedules with same master_schedule within past 3 months
        domain = [
            ('master_schedule_id', '=', master_schedule_id),
            ('class_date', '>=', date_from),
            ('class_date', '<=', today),
        ]

        # Filter by instructor: show only if replacement_instructor_id matches OR 
        # (instructor_id matches AND replacement_instructor_id is False)
        # This ensures we skip weeks where the instructor is not assigned
        domain.append('|')
        domain.append(('replacement_instructor_id', '=', target_instructor_id))
        domain.append('&')
        domain.append(('instructor_id', '=', target_instructor_id))
        domain.append(('replacement_instructor_id', '=', False))
        
        # Only show completed classes (historical data)
        # Note: We're already filtering by state in the SQL view
        return self.sudo().search(domain, order='class_date desc, start_datetime desc').ids

    @api.model
    def get_master_schedule_attendance_detail(self, class_schedule_id):
        """
        Get 3 months of attendance detail for all class schedules with the same
        master_schedule (or same class when master_schedule is not set),
        without filtering by instructor.
        """
        if not class_schedule_id:
            return []

        # Get the underlying class.schedule (sudo, read-only)
        class_schedule = self.env['class.schedule'].sudo().browse(class_schedule_id)
        if not class_schedule or not class_schedule.exists():
            return []

        master_schedule_id = class_schedule.master_schedule_id.id
        class_id = class_schedule.class_id.id if class_schedule.class_id else False

        # Date range: past 3 months from today
        today = fields.Date.today()
        date_from = today - timedelta(days=90)

        # Build domain
        domain = [
            ('class_date', '>=', date_from),
            ('class_date', '<=', today),
        ]

        # Prefer grouping by master_schedule; fallback to class_id
        if master_schedule_id:
            domain.append(('master_schedule_id', '=', master_schedule_id))
        elif class_id:
            domain.append(('class_id', '=', class_id))
        else:
            return []

        # No instructor filter here – we want all instructors for the class
        records = self.sudo().search(domain, order='class_date desc, start_datetime desc')
        return records.ids

    def action_open_class_schedule(self):
        """Open the class schedule form view"""
        self.ensure_one()
        if not self.class_schedule_id:
            return False
        
        return {
            'type': 'ir.actions.act_window',
            'name': 'Class Schedule',
            'res_model': 'class.schedule',
            'res_id': self.class_schedule_id.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'edit': False,
                'create': False,
                'delete': False,
            },
        }
