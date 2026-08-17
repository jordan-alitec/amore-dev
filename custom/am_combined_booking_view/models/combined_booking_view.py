from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo import tools
import logging

_logger = logging.getLogger(__name__)


class CombinedBookingView(models.Model):
    _name = 'combined.booking.view'
    _description = 'Combined Booking View (Service, Trainer, Class)'
    _auto = False
    _order = 'datetime_start desc'

    # Common fields across all booking types
    name = fields.Char('Name', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Member', readonly=True)
    membership = fields.Char('Membership', readonly=True)
    mobile = fields.Char('Mobile', readonly=True)
    datetime_start = fields.Datetime('Start', readonly=True)
    datetime_end = fields.Datetime('End', readonly=True)
    booking_date = fields.Date('Booking Date', readonly=True)
    state = fields.Selection([
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('waiting_list', 'Waiting List'),
        ('absent', 'Absent'),
        ('checked_in', 'Checked In'),
        ('checked_out', 'Checked Out'),
        ('cancelled', 'Cancelled'),
        ('complete', 'Completed'),
        ('completed', 'Completed'),
        ('booked', 'Booked'),
        ('show_up', 'Show up'),
        ('attended', 'Attended'),
        ('trainer_cancelled', 'Trainer Cancelled'),
        ('forfeited', 'No Show'),
        ('book', 'Confirmed'),
        ('open', 'Open')
    ], string='Status', readonly=True)
    
    # Booking type identification
    booking_type = fields.Selection([
        ('service', 'Service Booking'),
        ('trainer', 'Trainer Booking'),
        ('class', 'Class Booking')
    ], string='Booking Type', readonly=True)
    
    # Service booking specific fields
    consultant_id = fields.Many2one('hr.employee', 'Consultant', readonly=True)
    therapist_id = fields.Many2one('hr.employee', 'Therapist', readonly=True)
    category_id = fields.Many2one('product.activity.type', 'Category', readonly=True)
    
    # Trainer booking specific fields
    trainer_id = fields.Many2one('hr.employee', 'Trainer', readonly=True)
    
    # Class booking specific fields
    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', readonly=True)
    class_start_datetime = fields.Datetime('Class Start', readonly=True)
    class_end_datetime = fields.Datetime('Class End', readonly=True)
    
    # Company
    company_id = fields.Many2one('res.company', 'Branch', readonly=True)
    
    # Original record ID for navigation
    original_id = fields.Integer('Original Record ID', readonly=True)
    
    # Display fields
    booking_display = fields.Char('Booking Info', compute='_compute_booking_display', readonly=True)
    instructor_display = fields.Char('Instructor', compute='_compute_instructor_display', readonly=True)
    spot_number = fields.Integer('Spot Number', readonly=True)

    def _compute_booking_display(self):
        """Compute display information for each booking type"""
        for record in self:
            if record.booking_type == 'service':
                record.booking_display = f"Service: {record.category_id.name or 'N/A'}"
            elif record.booking_type == 'trainer':
                record.booking_display = f"Personal Training - {record.trainer_id.name or 'N/A'}"
            elif record.booking_type == 'class':
                if record.class_schedule_id:
                    # temporary use browse function to return display name
                        schedule = self.env['class.booking'].sudo().browse(record.original_id).class_schedule_id
                        record.booking_display = f"Class: {schedule.display_name}"
        
                else:
                    record.booking_display = f"Class: N/A"
            else:
                record.booking_display = 'Unknown'

    def _employee_display_label(self, employee):
        """Prefer hr.employee short_code when set; otherwise name."""
        if not employee:
            return False
        code = getattr(employee, 'short_code', None) or ''
        code = str(code).strip() if code else ''
        if code:
            return code
        return employee.name or False

    def _compute_instructor_display(self):
        """Compute instructor information for each booking type"""
        for record in self:
            if record.booking_type == 'service':
                label = record._employee_display_label(record.therapist_id)
                if not label:
                    label = record._employee_display_label(record.consultant_id)
                record.instructor_display = label or 'N/A'
            elif record.booking_type == 'trainer':
                record.instructor_display = record._employee_display_label(record.trainer_id) or 'N/A'
            elif record.booking_type == 'class':
                if record.class_schedule_id:
                    schedule = self.env['class.booking'].sudo().browse(record.original_id).class_schedule_id
                    record.instructor_display = record._employee_display_label(schedule.instructor_id) or 'N/A'
                else:
                    record.instructor_display = 'N/A'
            else:
                record.instructor_display = 'N/A'

    def init(self):
        """Initialize the view by creating the SQL query"""
        tools.drop_view_if_exists(self.env.cr, self._table)
        
        # Create the combined view using UNION ALL
        query = """
        CREATE OR REPLACE VIEW %s AS (
            -- Service Bookings
            SELECT 
                'service_' || sb.id::text as id,
                sb.id as original_id,
                sb.name,
                sb.partner_id,
                rp.membership,
                rp.mobile,
                sb.datetime_start,
                sb.datetime_end,
                sb.booking_date,
                sb.state,
                'service' as booking_type,
                sb.consultant_id,
                sb.therapist_id,
                sb.category_id,
                NULL::integer as trainer_id,
                NULL::integer as class_schedule_id,
                NULL::timestamp as class_start_datetime,
                NULL::timestamp as class_end_datetime,
                NULL::integer AS spot_number,
                sb.company_id,
                sb.create_date,
                sb.write_date,
                sb.create_uid,
                sb.write_uid
            FROM service_booking sb
            LEFT JOIN res_partner rp ON sb.partner_id = rp.id
            WHERE sb.partner_id IS NOT NULL
            
            UNION ALL
            
            -- Trainer Bookings
            SELECT 
                'trainer_' || tb.id::text as id,
                tb.id as original_id,
                rp.name as name,
                tb.partner_id,
                rp.membership,
                rp.mobile,
                tb.datetime_start,
                tb.datetime_end,
                tb.booking_date,
                tb.state,
                'trainer' as booking_type,
                NULL::integer as consultant_id,
                NULL::integer as therapist_id,
                NULL::integer as category_id,
                tb.trainer_id,
                NULL::integer as class_schedule_id,
                NULL::timestamp as class_start_datetime,
                NULL::timestamp as class_end_datetime,
                NULL::integer AS spot_number,
                tb.company_id,
                tb.create_date,
                tb.write_date,
                tb.create_uid,
                tb.write_uid
            FROM trainer_booking tb
            LEFT JOIN res_partner rp ON tb.partner_id = rp.id
            WHERE tb.partner_id IS NOT NULL
            
            UNION ALL
            
            -- Class Bookings
            SELECT 
                'class_' || cb.id::text as id,
                cb.id as original_id,
                cb.partner_id::text as name,
                cb.partner_id,
                rp.membership,
                rp.mobile,
                cb.class_start_datetime as datetime_start,
                cb.class_end_datetime as datetime_end,
                cb.class_start_datetime::date as booking_date,
                cb.state,
                'class' as booking_type,
                NULL::integer as consultant_id,
                NULL::integer as therapist_id,
                NULL::integer as category_id,
                NULL::integer as trainer_id,
                cb.class_schedule_id,
                cb.class_start_datetime,
                cb.class_end_datetime,
                cb.spot as spot_number,
                cb.company_id,
                cb.create_date,
                cb.write_date,
                cb.create_uid,
                cb.write_uid
            FROM class_booking cb
            LEFT JOIN res_partner rp ON cb.partner_id = rp.id
            WHERE cb.partner_id IS NOT NULL
        )
        """ % self._table
        
        self.env.cr.execute(query)

    def action_open_original_booking(self):
        """Open the original booking record"""
        self.ensure_one()
        
        # Extract the original ID from the combined view ID
        original_id = self.original_id
        
        if self.booking_type == 'service':
            return {
                'type': 'ir.actions.act_window',
                'name': 'Service Booking',
                'res_model': 'service.booking',
                'res_id': original_id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif self.booking_type == 'trainer':
            return {
                'type': 'ir.actions.act_window',
                'name': 'Trainer Booking',
                'res_model': 'trainer.booking',
                'res_id': original_id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif self.booking_type == 'class':
            return {
                'type': 'ir.actions.act_window',
                'name': 'Class Booking',
                'res_model': 'class.booking',
                'res_id': original_id,
                'view_mode': 'form',
                'target': 'current',
            }
        
        return {'type': 'ir.actions.act_window_close'}
