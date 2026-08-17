from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizEditClassSchedule(models.TransientModel):
    _name = 'wiz.edit.class.schedule'
    _description = 'Edit Class Schedule'

    class_schedule_id = fields.Many2one('class.schedule', 'Class Schedule', required=True)
    employee_id = fields.Many2one('hr.employee', 'Current User', required=True)
    
    # Editable fields
    booking_limit = fields.Integer('Booking Limit')
    class_id = fields.Many2one('fitness.class', 'Class')
    studio_id = fields.Many2one('branch.studio', 'Studio')
    instructor_id = fields.Many2one('hr.employee', 'Instructor', domain=[('job_id.is_instructor', '=', True)])
    replacement_instructor_id = fields.Many2one('hr.employee', domain=[('job_id.is_instructor', '=', True)])
    start_datetime = fields.Datetime('Start Datetime')
    end_datetime = fields.Datetime('End Datetime')
    class_period_type = fields.Selection([
        ('normal', 'Normal'),
        ('non_peak', 'Non Peak')
    ], string='Class Period Type', default='normal', help='Normal: Peak period class. Non Peak: Non-peak period class.')
    peak_periods = fields.Boolean('Peak Period')  # Deprecated: Use class_period_type instead

    def verify_mandatory_fields(self):
        self.ensure_one()
        if not self.employee_id.user_id:
            raise UserError('This employee does not have an associated user account.')

        if not self.class_schedule_id:
            raise UserError('Class schedule not found')

    @api.onchange('class_schedule_id')
    def _onchange_class_schedule_id(self):
        """When opening the wizard, default class_id from the selected class schedule."""
        for wizard in self:
            if wizard.class_schedule_id:
                wizard.class_id = wizard.class_schedule_id.class_id

    def _prepare_schedule_vals(self):
        self.ensure_one()
        schedule = self.class_schedule_id
        schedule_data = {}

        field_pairs = {
            'booking_limit': self.booking_limit,
            'class_id': self.class_id.id if self.class_id else False,
            'studio_id': self.studio_id.id if self.studio_id else False,
            'instructor_id': self.instructor_id.id if self.instructor_id else False,
            'replacement_instructor_id': self.replacement_instructor_id.id if self.replacement_instructor_id else False,
            'class_period_type': self.class_period_type,
        }

        for field_name, new_value in field_pairs.items():
            current_value = getattr(schedule, field_name)
            if hasattr(current_value, 'id'):
                current_value = current_value.id or False
            if new_value != current_value:
                schedule_data[field_name] = new_value

        # Add datetime fields if they are set
        if self.start_datetime and self.start_datetime != schedule.start_datetime:
            schedule_data['start_datetime'] = self.start_datetime
        if self.end_datetime and self.end_datetime != schedule.end_datetime:
            schedule_data['end_datetime'] = self.end_datetime

        return schedule_data

    def _post_action_message(self, schedule_id, message):
        self.ensure_one()
        odoobot = self.employee_id.user_id.id

        schedule_id.with_user(odoobot).sudo().message_post(
            body=message,
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )

    def confirm_modify(self):
        self.ensure_one()
        if not self.class_schedule_id:
            raise UserError('No schedule to modify')
        
        odoobot = self.env.ref('base.user_root')
        self.verify_mandatory_fields()

        existing_schedule = self.class_schedule_id
        schedule_data = self._prepare_schedule_vals()
        
        # Track changes for logging
        changes_log = []
        schedule = existing_schedule
        
        if schedule_data.get('booking_limit') is not None and schedule_data.get('booking_limit') != schedule.booking_limit:
            changes_log.append(f"Booking Limit: {schedule.booking_limit} → {schedule_data.get('booking_limit')}")

        if schedule_data.get('class_id') is not None and schedule_data.get('class_id') != (schedule.class_id.id if schedule.class_id else False):
            old_name = schedule.class_id.name if schedule.class_id else 'None'
            new_class = self.env['fitness.class'].browse(schedule_data.get('class_id')) if schedule_data.get('class_id') else False
            new_name = new_class.name if new_class else 'None'
            changes_log.append(f"Class: {old_name} → {new_name}")
        
        if schedule_data.get('studio_id') is not None and schedule_data.get('studio_id') != schedule.studio_id.id:
            old_name = schedule.studio_id.name if schedule.studio_id else 'None'
            new_studio = self.env['branch.studio'].browse(schedule_data.get('studio_id')) if schedule_data.get('studio_id') else False
            new_name = new_studio.name if new_studio else 'None'
            changes_log.append(f"Studio: {old_name} → {new_name}")
        
        if schedule_data.get('instructor_id') is not None and schedule_data.get('instructor_id') != (schedule.instructor_id.id if schedule.instructor_id else False):
            old_name = schedule.instructor_id.name if schedule.instructor_id else 'None'
            new_instructor = self.env['hr.employee'].browse(schedule_data.get('instructor_id')) if schedule_data.get('instructor_id') else False
            new_name = new_instructor.name if new_instructor else 'None'
            changes_log.append(f"Instructor: {old_name} → {new_name}")
        
        if schedule_data.get('replacement_instructor_id') is not None and schedule_data.get('replacement_instructor_id') != (schedule.replacement_instructor_id.id if schedule.replacement_instructor_id else False):
            old_name = schedule.replacement_instructor_id.name if schedule.replacement_instructor_id else 'None'
            new_instructor = self.env['hr.employee'].browse(schedule_data.get('replacement_instructor_id')) if schedule_data.get('replacement_instructor_id') else False
            new_name = new_instructor.name if new_instructor else 'None'
            changes_log.append(f"Replacement Instructor: {old_name} → {new_name}")
        
        if schedule_data.get('class_period_type') is not None and schedule_data.get('class_period_type') != schedule.class_period_type:
            old_type = schedule.class_period_type or 'Normal'
            new_type = schedule_data.get('class_period_type') or 'Normal'
            changes_log.append(f"Class Period Type: {old_type} → {new_type}")
        
        if schedule_data.get('start_datetime') is not None and schedule_data.get('start_datetime') != schedule.start_datetime:
            old_start = schedule.start_datetime.strftime('%Y-%m-%d %H:%M') if schedule.start_datetime else 'None'
            new_start = schedule_data.get('start_datetime').strftime('%Y-%m-%d %H:%M') if schedule_data.get('start_datetime') else 'None'
            changes_log.append(f"Start Datetime: {old_start} → {new_start}")
        
        if schedule_data.get('end_datetime') is not None and schedule_data.get('end_datetime') != schedule.end_datetime:
            old_end = schedule.end_datetime.strftime('%Y-%m-%d %H:%M') if schedule.end_datetime else 'None'
            new_end = schedule_data.get('end_datetime').strftime('%Y-%m-%d %H:%M') if schedule_data.get('end_datetime') else 'None'
            changes_log.append(f"End Datetime: {old_end} → {new_end}")

        existing_schedule.with_user(odoobot).write(schedule_data)

        if changes_log:
            message = "Class Schedule Updated\nChanges made:\n" + "\n".join(f"  - {change}" for change in changes_log)
            _logger.info("Class Schedule edited by Employee: %s (ID: %s)\n%s", 
                       self.employee_id.name, self.employee_id.barcode, message)
        else:
            return {'type': 'ir.actions.act_window_close'}
            
        
        self._post_action_message(existing_schedule, message)
        return {'type': 'ir.actions.act_window_close'}
