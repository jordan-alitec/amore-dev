from odoo import fields, models, tools


class BusinessReportInstructorAttendance(models.Model):
    _name = 'business.report.instructor.attendance'
    _description = 'Business Report Instructor Attendance'
    _auto = False

    class_schedule_id = fields.Many2one('class.schedule', string='Class Schedule', readonly=True)
    class_id = fields.Many2one('fitness.class', string='Class', related='class_schedule_id.class_id', readonly=True)
    company_id = fields.Many2one('res.company', string='Branch', readonly=True)
    instructor_id = fields.Many2one('hr.employee', string='Instructor', readonly=True)
    replacement_instructor_id = fields.Many2one('hr.employee', string='Replacement Instructor', readonly=True)
    instructor_name = fields.Char(string='Instructor Name', readonly=True)
    attendance_count = fields.Integer(string='Attendance', readonly=True)
    start_datetime = fields.Datetime(string='Date', readonly=True)
    end_datetime = fields.Datetime(string='End Date', readonly=True)
    # Date used for calendar positioning (ignores time of day so that classes
    # on the same day are grouped together independent of start time)
    class_date = fields.Date(string='Class Date', readonly=True)
    class_limit = fields.Integer(string='Class Limit', readonly=True)
    instructor_attendance_id = fields.Many2one('fitness.instructor.attendance', string='Instructor Attendance', readonly=True)
    state = fields.Selection([
        ('new', 'Scheduled'),
        ('registration', 'Open for Booking'),
        ('completed', 'Completed'),
        ('trainer_cancelled', 'Trainer Cancelled'),
        ('cancelled', 'Cancelled')
    ], string='Status', readonly=True)
    
    # Computed field for attendance status
    attendance_status = fields.Selection([
        ('no_show', 'No Show'),
        ('show_up', 'Show Up'),
        ('replacement', 'Replacement Instructor')
    ], string='Attendance Status', compute='_compute_attendance_status', store=False)

    def _compute_attendance_status(self):
        """Compute attendance status based on instructor_attendance_id and replacement_instructor_id"""
        for record in self:
            if record.replacement_instructor_id:
                record.attendance_status = 'replacement'
            elif record.instructor_attendance_id:
                record.attendance_status = 'show_up'
            elif record.state == 'completed':
                record.attendance_status = 'no_show'
            else:
                record.attendance_status = False

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    cs.id as id,
                    cs.id as class_schedule_id,
                    cs.company_id as company_id,
                    cs.instructor_id as instructor_id,
                    cs.replacement_instructor_id as replacement_instructor_id,
                    CASE 
                        WHEN cs.replacement_instructor_id IS NOT NULL THEN emp_rep.name
                        ELSE emp_main.name
                    END as instructor_name,
                    count(cb.id) as attendance_count,
                    cs.start_datetime as start_datetime,
                    cs.end_datetime as end_datetime,
                    cs.start_datetime::date as class_date,
                    cs.class_limit as class_limit,
                    cs.instructor_attendance_id as instructor_attendance_id,
                    cs.state as state
                FROM
                    class_schedule cs
                    LEFT JOIN class_booking cb ON cb.class_schedule_id = cs.id AND cb.state IN ('attended', 'show_up')
                    LEFT JOIN hr_employee emp_main ON emp_main.id = cs.instructor_id
                    LEFT JOIN hr_employee emp_rep ON emp_rep.id = cs.replacement_instructor_id
                WHERE
                    cs.instructor_id IS NOT NULL
                GROUP BY
                    cs.id,
                    cs.company_id,
                    cs.instructor_id,
                    cs.replacement_instructor_id,
                    emp_main.name,
                    emp_rep.name,
                    cs.start_datetime,
                    cs.end_datetime,
                    cs.start_datetime::date,
                    cs.class_limit,
                    cs.instructor_attendance_id,
                    cs.state
            )
        """ % (self._table))
