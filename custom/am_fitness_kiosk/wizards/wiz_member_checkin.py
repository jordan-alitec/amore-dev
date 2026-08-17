# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class WizMemberCheckin(models.TransientModel):
    _name = 'wiz.member.checkin'
    _description = 'Member Check-in Wizard'

    partner_id = fields.Many2one('res.partner', string='Member', required=True)
    membership = fields.Char(string="Membership", related="partner_id.membership", readonly=True)
    partner_image = fields.Binary(related='partner_id.image_1920', string='Member Image', readonly=True)
    
    # Check-in details
    checkin_time = fields.Datetime('Check-in Time', default=fields.Datetime.now, required=True)
    latitude = fields.Float('Check-in Latitude', digits=(16, 8), default=0)
    longitude = fields.Float('Check-in Longitude', digits=(16, 8), default=0)
    
    # Booking information (computed)
    active_class_booking = fields.Many2one('class.booking', string='Active Class Booking', readonly=True)
    active_service_booking = fields.Many2one('service.booking', string='Active Service Booking', readonly=True)
    checkin_type = fields.Selection([
        ('class', 'Class'),
        ('service', 'Service'),
        ('general', 'General Gym Access')
    ], string='Check-in Type', readonly=True)
    
    # Display information
    booking_info = fields.Text('Booking Information', readonly=True)
    message = fields.Text('Message', readonly=True)

    @api.onchange('partner_id', 'checkin_time')
    def _onchange_partner_checkin_time(self):
        """Update booking information when partner or checkin time changes"""
        if not self.partner_id or not self.checkin_time:
            self.active_class_booking = False
            self.active_service_booking = False
            self.checkin_type = False
            self.booking_info = False
            self.message = False
            return

        # Find active class booking
        class_booking = self._find_active_class_booking(self.partner_id, self.checkin_time)
        self.active_class_booking = class_booking

        # Find active service booking
        service_booking = self._find_active_service_booking(self.partner_id, self.checkin_time)
        self.active_service_booking = service_booking

        # Determine check-in type and display information
        if class_booking:
            self.checkin_type = 'class'
            self.booking_info = f"Class: {class_booking.class_schedule_id.fitness_class_id.name}\n" \
                              f"Time: {class_booking.class_start_datetime} - {class_booking.class_end_datetime}\n" \
                              f"Instructor: {class_booking.class_schedule_id.instructor_id.name}"
            self.message = "Member will be checked in for their scheduled class."
        elif service_booking:
            self.checkin_type = 'service'
            self.booking_info = f"Service: {service_booking.category_id.name}\n" \
                              f"Time: {service_booking.datetime_start} - {service_booking.datetime_end}\n" \
                              f"Consultant: {service_booking.consultant_id.name}"
            self.message = "Member will be checked in for their scheduled service."
        else:
            self.checkin_type = 'general'
            self.booking_info = "No active booking found for this time."
            self.message = "Member will be logged as general gym access."

    def _find_active_class_booking(self, partner, checkin_time):
        """Find active class booking for the member at the given time"""
        domain = [
            ('partner_id', '=', partner.id),
            ('state', 'in', ['booked', 'waiting_list']),
            ('class_start_datetime', '<=', checkin_time),
            ('class_end_datetime', '>=', checkin_time),
        ]
        
        class_bookings = self.env['class.booking'].search(domain, limit=1)
        return class_bookings[0] if class_bookings else False

    def _find_active_service_booking(self, partner, checkin_time):
        """Find active service booking for the member at the given time"""
        domain = [
            ('partner_id', '=', partner.id),
            ('state', '=', 'confirmed'),
            ('datetime_start', '<=', checkin_time),
            ('datetime_end', '>=', checkin_time),
        ]
        
        service_bookings = self.env['service.booking'].search(domain, limit=1)
        return service_bookings[0] if service_bookings else False

    def action_checkin(self):
        """Process the member check-in"""
        if not self.partner_id:
            raise UserError(_('Please select a member to check in.'))

        try:
            checkin_model = self.env['member.checkin']
            branch = checkin_model._resolve_member_branch(self.partner_id)
            result = checkin_model.submit_kiosk_scan(
                self.partner_id,
                branch,
                scan_at=self.checkin_time,
            )
            checkin = checkin_model.search(
                [('checkin_uuid', '=', result.get('checkin_id'))], limit=1
            )
            if not checkin:
                raise UserError(_('Check-in failed.'))

            if result.get('status') != 'success':
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Check-in Not Allowed'),
                        'message': result.get('message') or _('Check-in is not allowed.'),
                        'type': 'danger',
                        'sticky': False,
                    }
                }

            # Show success message
            message = _('Member %s has been successfully checked in as %s.') % (
                self.partner_id.name,
                dict(checkin._fields['checkin_type'].selection)[checkin.checkin_type]
            )
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Check-in Successful'),
                    'message': message,
                    'type': 'success',
                    'sticky': False,
                }
            }

        except Exception as error:
            _logger.error('Wizard check-in failed (%s)', type(error).__name__)
            raise UserError(_('Check-in failed: %s') % str(error))

    def action_cancel(self):
        """Cancel the wizard"""
        return {'type': 'ir.actions.act_window_close'}
