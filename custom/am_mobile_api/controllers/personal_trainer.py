# -*- coding: utf-8 -*-

import json
import logging
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import pytz

from odoo import http, fields
from odoo.http import request
from odoo.exceptions import ValidationError, UserError, AccessError

from .general import AmoreApiController

_logger = logging.getLogger(__name__)


class AmorePersonalTrainerApiController(AmoreApiController):
    """
    Personal Trainer API Controller for Amore Mobile API
    Implements comprehensive personal trainer booking and management endpoints
    
    API Endpoints Overview:
    ======================
    
    1. GET AVAILABLE SLOTS
       POST /amore/api/personal-training/available-slots
       - Get all available trainer slots
       - Optional filters: trainer_id, start_date, end_date
       
    2. BOOK SESSION
       POST /amore/api/personal-training/book
       - Book a personal trainer session
       - Required: booking_id, member_id OR membership_number
       
    3. EDIT BOOKING
       POST /amore/api/personal-training/edit-booking
       - Reschedule an existing booking to a different slot
       - Required: booking_id, new_booking_id, member_id OR membership_number
       
    4. CANCEL BOOKING
       POST /amore/api/personal-training/cancel
       - Cancel an existing booking
       - Required: booking_id, member_id OR membership_number
       
    5. GET MEMBER BOOKINGS
       POST /amore/api/personal-training/member-bookings
       - Get all bookings for a specific member
       - Required: member_id OR membership_number
       - Optional filters: start_date, end_date, state
       
    6. GET TRAINERS
       POST /amore/api/personal-training/trainers
       - Get list of all available personal trainers
       - No parameters required
       
    7. CHECK IN MEMBER
       POST /amore/api/personal-training/check-in
       - Check in a member for their PT session
       - Required: booking_id, member_id OR membership_number
    
    Authentication:
    ===============
    All endpoints require API key authentication via Authorization header:
    Authorization: Basic [api_key]
    
    The API key is configured in ir.config_parameter with key 'am_mobile_api.api_key'
    and authenticated against the Mobile Bot user (am_mobile_api.user_mobile_bot).
    
    Booking States:
    ==============
    - open: Available slot (not booked)
    - book: Confirmed booking
    - absent: Member didn't show up
    - checked_in: Member checked in
    - complete: Session completed
    - cancelled: Booking cancelled
    
    Trainer Types:
    =============
    - employee: Full-time employee trainer
    - freelance: Freelance trainer
    
    Error Handling:
    ==============
    All endpoints return standardized error responses:
    {
        "success": false,
        "error": "Error message",
        "status_code": 400
    }
    
    Common HTTP Status Codes:
    - 200: Success
    - 400: Bad Request (validation errors)
    - 401: Unauthorized (API key issues)
    - 403: Forbidden (permission denied)
    - 404: Not Found (resource not found)
    - 409: Conflict (business rule violation)
    - 500: Internal Server Error
    """
        

       

    def _parse_api_datetime(self, value):
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo:
            parsed = parsed.astimezone(pytz.UTC).replace(tzinfo=None)
        return parsed

    def _parse_json_data(self):
        """Parse JSON data from request with error handling"""
        try:
            return json.loads(request.httprequest.data) if request.httprequest.data else {}
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON data: {str(e)}")

    def _book_existing_slot(self, data):
        """Book an existing trainer slot"""
        booking_id = data.get('booking_id')
        member_id = data.get('member_id')
        membership_number = data.get('membership_number')
        
        if not booking_id:
            return self._error_response("booking_id is required", 400)
        
        # Find member by ID or membership number
        partner = None
        if member_id:
            partner = request.env['res.partner'].sudo().browse(member_id)
            if not partner.exists():
                return self._error_response("Member not found", 404)
        elif membership_number:
            partner = request.env['res.partner'].sudo().search([('membership', '=ilike', membership_number)], limit=1)
            if not partner:
                return self._error_response("Member not found with this membership number", 404)
        else:
            return self._error_response("Either member_id or membership_number is required", 400)
        
        # Get the booking slot
        booking = request.env['trainer.booking'].sudo().browse(booking_id)
        if not booking.exists():
            return self._error_response("Booking slot not found", 404)
        
        # Check if slot is available
        if booking.partner_id:
            return self._error_response("This slot has already been booked", 409)
        
        if booking.state != 'open':
            return self._error_response("This slot is not available for booking", 409)
        
        booking.sudo().write({
            'partner_id': partner.id,
            'state': 'book',
        })
        
        return {
            'success': True,
            'booking': self._format_booking_data(booking),
            'message': 'Personal trainer session booked successfully'
        }

    def _create_new_booking(self, data):
        """Create a new trainer booking"""
        membership_id = data.get('membership_id')
        trainer_id = data.get('trainer_id')
        datetime_start = data.get('datetime_start')
        datetime_end = data.get('datetime_end')
        branch_code = data.get('branch')
        special_requests = data.get('special_requests', '')
        
        # Validation Check
        if branch_code:
            branch = request.env['res.company'].sudo().search([('company_registry', '=', branch_code)], limit=1)
            if not branch:
                return self._error_response("Branch not found", 404)
            branch_id = branch.id
        else:
            return self._error_response("Branch is required", 400)
        # Validate required fields
        if not membership_id:
            return self._error_response("membership_id is required", 400)
        if not trainer_id:
            return self._error_response("trainer_id is required", 400)
        if not datetime_start:
            return self._error_response("datetime_start is required", 400)
        if not datetime_end:
            return self._error_response("datetime_end is required", 400)
        # Convert datetime strings to datetime objects
        try:
            start_dt = self._parse_api_datetime(datetime_start)
            end_dt = self._parse_api_datetime(datetime_end)
        except ValueError:
            return self._error_response("Invalid datetime format. Use YYYY-MM-DDTHH:MM:SS", 400)

        if start_dt < datetime.now():
            return self._error_response("Start datetime cannot be in the past", 400)
        if end_dt < datetime.now():
            return self._error_response("End datetime cannot be in the past", 400)
        if start_dt >= end_dt:
            return self._error_response("Start datetime cannot be greater than end datetime", 400)
        
        # Find member by membership ID
        partner = request.env['res.partner'].sudo().search([('membership', '=ilike', membership_id)], limit=1)
       
        if not partner:
            return self._error_response("Member not found with this membership number", 404)
       
        # Validate trainer exists
        trainer = request.env['hr.employee'].sudo().browse(trainer_id)
        if not trainer:
            return self._error_response("Trainer not found", 404)
        
        # Check if trainer is available at this time
        conflicting_booking = request.env['trainer.booking'].sudo().search([
            ('trainer_id', '=', trainer_id),
            ('datetime_start', '<', end_dt),
            ('datetime_end', '>', start_dt),
            ('company_id', '=', branch_id),
            ('state', 'not in', ['cancelled'])
        ])
      
        if conflicting_booking:
            return self._error_response("Trainer is not available at this time", 409)
      
        
        # Create new booking
        booking_vals = {
            'partner_id': partner.id,
            'trainer_id': trainer_id,
            'datetime_start': start_dt,
            'datetime_end': end_dt,
            # 'booking_date': start_dt.date(),
            'state': 'book',
            'created_by_employee_id': request.env.employee_id,
            # 'remarks': special_requests,
            # Temporarily set company id to 1
            'company_id': branch_id,
        }
 
        booking = request.env['trainer.booking'].sudo().with_user(request.env.user).create(booking_vals)
       
        # Process the booking (validate package, etc.)
        # try:
        #     booking.action_book_trainer(partner)
        # except ValidationError as e:
        #     # If booking fails due to package validation, delete the booking and return error
        #     booking.unlink()
        #     return self._error_response(str(e), 400)
       
        return {
            'success': True,
            'booking': self._format_booking_data(booking),
            'message': 'Personal trainer session booked successfully'
        }

    def _format_booking_data(self, booking):
        """Format booking data for API response"""
        if not booking:
            return None
        
        # Use sudo() to bypass multi-company restrictions when accessing trainer name
        trainer_name = booking.trainer_id.sudo().name if booking.trainer_id else 'N/A'
        
        return {
            'id': booking.id,
            'trainer_id': booking.trainer_id.id if booking.trainer_id else None,
            'trainer_name': trainer_name,
            'member_id': booking.partner_id.id if booking.partner_id else None,
            'member_name': booking.partner_id.name if booking.partner_id else None,
            'membership_number': booking.partner_id.membership if booking.partner_id else None,
            'start_datetime': booking.datetime_start.isoformat() if booking.datetime_start else None,
            'end_datetime': booking.datetime_end.isoformat() if booking.datetime_end else None,
            'state': booking.state,
            'booking_date': booking.booking_date.isoformat() if booking.booking_date else None,
            'company_id': booking.company_id.id if booking.company_id else None,
            'company_name': booking.company_id.name if booking.company_id else None,
            # 'notes': booking.notes or '',
            # 'special_requests': booking.notes or '',
        }

    def _get_available_slots(self, trainer_id=None, start_date=None, end_date=None):
        """Get available trainer slots"""
        domain = [
            ('partner_id', '=', False),  # Not booked
            ('state', '=', 'open'),      # Available
        ]
        
        if trainer_id:
            domain.append(('trainer_id', '=', trainer_id))
        
        if start_date:
            domain.append(('datetime_start', '>=', start_date))
        
        if end_date:
            domain.append(('datetime_start', '<=', end_date))
        
        bookings = request.env['trainer.booking'].search(domain)
        return [self._format_booking_data(booking) for booking in bookings]

    # --- PERSONAL TRAINER BOOKING ENDPOINTS ---

    @http.route('/amore/api/personal-training/available-slots', type='json', auth='none', methods=['POST'], csrf=False)
    def get_available_slots(self, **kw):
        """
        Get available personal trainer slots
        
        Parameters:
        -----------
        trainer_id (int, optional): Filter by specific trainer ID
        start_date (string, optional): Start date filter in ISO format (e.g., "2024-01-01T00:00:00Z")
        end_date (string, optional): End date filter in ISO format (e.g., "2024-12-31T23:59:59Z")
        
        Response:
        ---------
        {
            "success": true,
            "slots": [
                {
                    "id": 123,
                    "trainer_id": 45,
                    "trainer_name": "John Trainer",
                    "member_id": null,
                    "member_name": null,
                    "membership_number": null,
                    "start_datetime": "2024-01-15T14:00:00",
                    "end_datetime": "2024-01-15T15:00:00",
                    "state": "open",
                    "booking_date": "2024-01-15",
                    "company_id": 1,
                    "company_name": "Main Company"
                }
            ],
            "count": 1,
            "message": "Found 1 available slots"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "Failed to get available slots: [error details]",
            "status_code": 500
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            data = self._parse_json_data()
            trainer_id = data.get('trainer_id')
            start_date = data.get('start_date')
            end_date = data.get('end_date')
            
            # Convert string dates to datetime if provided
            if start_date:
                start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            if end_date:
                end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            
            slots = self._get_available_slots(trainer_id, start_date, end_date)
            
            return {
                'success': True,
                'slots': slots,
                'count': len(slots),
                'message': f'Found {len(slots)} available slots'
            }
            
        except ValueError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error getting available slots: {e}")
            return self._error_response(f"Failed to get available slots: {str(e)}", 500)

    @http.route('/amore/api/personal-training/book', type='json', auth='none', methods=['POST'], csrf=False)
    def book_personal_trainer(self, **kw):
        """
        Book a personal trainer session
        
        Parameters (Option 1 - Book existing slot):
        -----------
        booking_id (int, required): ID of the available slot to book
        member_id (int, optional): Partner ID of the member
        membership_number (string, optional): Membership number of the member
        
        Parameters (Option 2 - Create new booking):
        -----------
        membership_id (string, required): Membership number of the member
        trainer_id (int, required): ID of the trainer
        datetime_start (string, required): Start datetime in ISO format (e.g., "2025-10-08T09:00:00")
        datetime_end (string, required): End datetime in ISO format (e.g., "2025-10-08T10:00:00")
        special_requests (string, optional): Special requests or notes
        
        Note: Either use Option 1 (booking_id) OR Option 2 (membership_id + trainer_id + datetime)
        
        Response:
        ---------
        {
            "success": true,
            "booking": {
                "id": 123,
                "trainer_id": 45,
                "trainer_name": "John Trainer",
                "member_id": 67,
                "member_name": "Jane Member",
                "membership_number": "MEM001",
                "start_datetime": "2024-01-15T14:00:00",
                "end_datetime": "2024-01-15T15:00:00",
                "state": "book",
                "booking_date": "2024-01-15",
                "company_id": 1,
                "company_name": "Main Company"
            },
            "message": "Personal trainer session booked successfully"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "This slot has already been booked",
            "status_code": 409
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            data = self._parse_json_data()
            
            # Check which booking method is being used
            booking_id = data.get('booking_id')
            membership_id = data.get('membership_id')
            
            if membership_id:
                # Option 2: Create new booking
                return self._create_new_booking(data)
            else:
                return self._error_response("Either booking_id (for existing slot) or membership_id (for new booking) is required", 400)
            
        except ValueError as e:
            return self._error_response(str(e), 400)
        except ValidationError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error booking personal trainer: {e}")
            return self._error_response(f"Failed to book session: {str(e)}", 500)

    @http.route('/amore/api/personal-training/edit-booking', type='json', auth='none', methods=['POST'], csrf=False)
    def edit_personal_trainer_booking(self, **kw):
        """
        Edit an existing personal trainer booking (reschedule to a different slot)
        
        Parameters:
        -----------
        booking_id (int, required): ID of the current booking to modify
        new_booking_id (int, required): ID of the new slot to book
        member_id (int, optional): Partner ID of the member
        membership_number (string, optional): Membership number of the member
        
        Note: Either member_id OR membership_number is required
        
        Response:
        ---------
        {
            "success": true,
            "old_booking": {
                "id": 123,
                "trainer_id": 45,
                "trainer_name": "John Trainer",
                "member_id": 67,
                "member_name": "Jane Member",
                "membership_number": "MEM001",
                "start_datetime": "2024-01-15T14:00:00",
                "end_datetime": "2024-01-15T15:00:00",
                "state": "cancelled",
                "booking_date": "2024-01-15",
                "company_id": 1,
                "company_name": "Main Company"
            },
            "new_booking": {
                "id": 124,
                "trainer_id": 46,
                "trainer_name": "Jane Trainer",
                "member_id": 67,
                "member_name": "Jane Member",
                "membership_number": "MEM001",
                "start_datetime": "2024-01-16T16:00:00",
                "end_datetime": "2024-01-16T17:00:00",
                "state": "book",
                "booking_date": "2024-01-16",
                "company_id": 1,
                "company_name": "Main Company"
            },
            "message": "Personal trainer session updated successfully"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "You can only edit your own bookings",
            "status_code": 403
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            data = self._parse_json_data()
            booking_id = data.get('booking_id')
            new_booking_id = data.get('new_booking_id')
            member_id = data.get('member_id')
            membership_number = data.get('membership_number')
            
            if not booking_id:
                return self._error_response("booking_id is required", 400)
        
            
            # Find member by ID or membership number
            partner = None
            if member_id:
                partner = request.env['res.partner'].browse(member_id)
                if not partner.exists():
                    return self._error_response("Member not found", 404)
            elif membership_number:
                partner = request.env['res.partner'].search([('membership', '=ilike', membership_number)], limit=1)
                if not partner.exists():
                    return self._error_response("Member not found with this membership number", 404)
            else:
                return self._error_response("Either member_id or membership_number is required", 400)
            
            # Get the current booking
            current_booking = request.env['trainer.booking'].browse(booking_id)
            if not current_booking.exists():
                return self._error_response("Current booking not found", 404)
            
            # Check if member owns this booking
            if current_booking.partner_id != partner:
                return self._error_response("You can only edit your own bookings", 403)
            
            # Get the new booking slot
            new_booking = request.env['trainer.booking'].browse(new_booking_id)
            if not new_booking.exists():
                return self._error_response("New booking slot not found", 404)
            
            # Check if new slot is available
            if new_booking.partner_id:
                return self._error_response("The new slot has already been booked", 409)
            
            if new_booking.state != 'open':
                return self._error_response("The new slot is not available", 409)
            
            # Cancel current booking and book new slot
            current_booking.action_cancel_trainer_booking()
            # new_booking.action_book_trainer(partner)
            
            return {
                'success': True,
                'old_booking': self._format_booking_data(current_booking),
                'new_booking': self._format_booking_data(new_booking),
                'message': 'Personal trainer session updated successfully'
            }
            
        except ValueError as e:
            return self._error_response(str(e), 400)
        except ValidationError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error editing personal trainer booking: {e}")
            return self._error_response(f"Failed to update booking: {str(e)}", 500)

    @http.route('/amore/api/personal-training/cancel', type='json', auth='none', methods=['POST'], csrf=False)
    def cancel_personal_trainer_booking(self, **kw):
        """
        Cancel a personal trainer booking
        
        Parameters:
        -----------
        booking_id (int, required): ID of the booking to cancel
        member_id (int, optional): Partner ID of the member
        membership_number (string, optional): Membership number of the member
        
        Note: Either member_id OR membership_number is required
        
        Response:
        ---------
        {
            "success": true,
            "booking": {
                "id": 123,
                "trainer_id": 45,
                "trainer_name": "John Trainer",
                "member_id": 67,
                "member_name": "Jane Member",
                "membership_number": "MEM001",
                "start_datetime": "2024-01-15T14:00:00",
                "end_datetime": "2024-01-15T15:00:00",
                "state": "cancelled",
                "booking_date": "2024-01-15",
                "company_id": 1,
                "company_name": "Main Company"
            },
            "message": "Booking cancelled successfully"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "This booking cannot be cancelled",
            "status_code": 409
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            data = self._parse_json_data()
            booking_id = int(data.get('booking_id'))
            membership_id = data.get('membership_id')
            
            if not booking_id:
                return self._error_response("booking_id is required", 400)
            
            # Find member by ID or membership number
            partner = None
            if membership_id:
                partner = request.env['res.partner'].sudo().search([('membership', '=ilike', membership_id)], limit=1)
                if not partner.exists():
                    return self._error_response("Member not found with this membership number", 404)
            else:
                return self._error_response("Either member_id or membership_number is required", 400)
            
            # Get the booking
            booking = request.env['trainer.booking'].sudo().browse(booking_id)
            if not booking.exists():
                return self._error_response("Booking not found", 404)
            
            # Check if member owns this booking
            if booking.partner_id != partner:
                return self._error_response("You can only cancel your own bookings", 403)
            
            # Check if booking can be cancelled
            if booking.state in ['cancelled', 'complete']:
                return self._error_response("This booking cannot be cancelled", 409)
            
            # Cancel the booking
            booking.action_cancel_trainer_booking()
            
            return {
                'success': True,
                'booking': self._format_booking_data(booking),
                'message': 'Booking cancelled successfully'
            }
            
        except ValueError as e:
            return self._error_response(str(e), 400)
        except ValidationError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error cancelling personal trainer booking: {e}")
            return self._error_response(f"Failed to cancel booking: {str(e)}", 500)

    @http.route('/amore/api/personal-training/member-bookings', type='json', auth='none', methods=['POST'], csrf=False)
    def get_member_bookings(self, **kw):
        """
        Get all bookings for a specific member
        
        Parameters:
        -----------
        member_id (int, optional): Partner ID of the member
        membership_number (string, optional): Membership number of the member
        start_date (string, optional): Start date filter in ISO format (e.g., "2024-01-01T00:00:00Z")
        end_date (string, optional): End date filter in ISO format (e.g., "2024-12-31T23:59:59Z")
        state (string, optional): Filter by booking state (open, book, absent, checked_in, complete, cancelled)
        
        Note: Either member_id OR membership_number is required
        
        Response:
        ---------
        {
            "success": true,
            "bookings": [
                {
                    "id": 123,
                    "trainer_id": 45,
                    "trainer_name": "John Trainer",
                    "member_id": 67,
                    "member_name": "Jane Member",
                    "membership_number": "MEM001",
                    "start_datetime": "2024-01-15T14:00:00",
                    "end_datetime": "2024-01-15T15:00:00",
                    "state": "book",
                    "booking_date": "2024-01-15",
                    "company_id": 1,
                    "company_name": "Main Company"
                }
            ],
            "count": 1,
            "member": {
                "id": 67,
                "name": "Jane Member",
                "membership_number": "MEM001"
            },
            "message": "Found 1 bookings for member"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "Member not found",
            "status_code": 404
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            data = self._parse_json_data()
            member_id = data.get('member_id')
            membership_number = data.get('membership_number')
            start_date = data.get('start_date')
            end_date = data.get('end_date')
            state = data.get('state')  # Filter by booking state
            
            # Find member by ID or membership number
            partner = None
            if member_id:
                partner = request.env['res.partner'].browse(member_id)
                if not partner.exists():
                    return self._error_response("Member not found", 404)
            elif membership_number:
                partner = request.env['res.partner'].search([('membership', '=ilike', membership_number)], limit=1)
                if not partner.exists():
                    return self._error_response("Member not found with this membership number", 404)
            else:
                return self._error_response("Either member_id or membership_number is required", 400)
            
            # Build domain for search
            domain = [('partner_id', '=', partner.id)]
            
            if start_date:
                start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                domain.append(('datetime_start', '>=', start_date))
            
            if end_date:
                end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                domain.append(('datetime_start', '<=', end_date))
            
            if state:
                domain.append(('state', '=', state))
            
            bookings = request.env['trainer.booking'].search(domain, order='datetime_start desc')
            
            return {
                'success': True,
                'bookings': [self._format_booking_data(booking) for booking in bookings],
                'count': len(bookings),
                'member': {
                    'id': partner.id,
                    'name': partner.name,
                    'membership_number': partner.membership
                },
                'message': f'Found {len(bookings)} bookings for member'
            }
            
        except ValueError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error getting member bookings: {e}")
            return self._error_response(f"Failed to get member bookings: {str(e)}", 500)

    @http.route('/amore/api/personal-training/trainers', type='json', auth='none', methods=['POST'], csrf=False)
    def get_trainers(self, **kw):
        """
        Get list of all available personal trainers
        
        Parameters:
        -----------
        No parameters required
        
        Response:
        ---------
        {
            "success": true,
            "trainers": [
                {
                    "id": 45,
                    "name": "John Trainer",
                    "trainer_type": "employee",
                    "company_id": 1,
                    "company_name": "Main Company"
                },
                {
                    "id": 46,
                    "name": "Jane Trainer",
                    "trainer_type": "freelance",
                    "company_id": 1,
                    "company_name": "Main Company"
                }
            ],
            "count": 2,
            "message": "Found 2 personal trainers"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "Failed to get trainers: [error details]",
            "status_code": 500
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            trainers = request.env['hr.employee'].sudo().search([
                ('is_personal_trainer', '=', True),
                ('active', '=', True)
            ])
            
            trainer_list = []
            for trainer in trainers:
                trainer_list.append({
                    'id': trainer.id,
                    'name': trainer.name,
                    'trainer_type': trainer.trainer_type,
                    'company_id': trainer.company_id.id if trainer.company_id else None,
                    'company_name': trainer.company_id.name if trainer.company_id else None,
                })
            
            return {
                'success': True,
                'trainers': trainer_list,
                'count': len(trainer_list),
                'message': f'Found {len(trainer_list)} personal trainers'
            }
            
        except ValueError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error getting trainers: {e}")
            return self._error_response(f"Failed to get trainers: {str(e)}", 500)

    @http.route('/amore/api/personal-training/check-in', type='json', auth='none', methods=['POST'], csrf=False)
    def check_in_member(self, **kw):
        """
        Check in a member for their personal trainer session
        
        Parameters:
        -----------
        booking_id (int, required): ID of the booking to check in
        member_id (int, optional): Partner ID of the member
        membership_number (string, optional): Membership number of the member
        
        Note: Either member_id OR membership_number is required
        
        Response:
        ---------
        {
            "success": true,
            "booking": {
                "id": 123,
                "trainer_id": 45,
                "trainer_name": "John Trainer",
                "member_id": 67,
                "member_name": "Jane Member",
                "membership_number": "MEM001",
                "start_datetime": "2024-01-15T14:00:00",
                "end_datetime": "2024-01-15T15:00:00",
                "state": "checked_in",
                "booking_date": "2024-01-15",
                "company_id": 1,
                "company_name": "Main Company"
            },
            "member": {
                "name": "Jane Member",
                "partner_id": 67
            },
            "required_fitness_package": true,
            "message": "Member checked in successfully"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "This booking is not in a state that allows check-in",
            "status_code": 409
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            data = self._parse_json_data()
            booking_id = data.get('booking_id')
            member_id = data.get('member_id')
            membership_number = data.get('membership_number')
            
            if not booking_id:
                return self._error_response("booking_id is required", 400)
            
            # Find member by ID or membership number
            partner = None
            if member_id:
                partner = request.env['res.partner'].browse(member_id)
                if not partner.exists():
                    return self._error_response("Member not found", 404)
            elif membership_number:
                partner = request.env['res.partner'].search([('membership', '=ilike', membership_number)], limit=1)
                if not partner.exists():
                    return self._error_response("Member not found with this membership number", 404)
            else:
                return self._error_response("Either member_id or membership_number is required", 400)
            
            # Get the booking
            booking = request.env['trainer.booking'].browse(booking_id)
            if not booking.exists():
                return self._error_response("Booking not found", 404)
            
            # Check if member owns this booking
            if booking.partner_id != partner:
                return self._error_response("You can only check in to your own bookings", 403)
            
            # Check if booking is in correct state for check-in
            if booking.state != 'book':
                return self._error_response("This booking is not in a state that allows check-in", 409)
            
            # Perform check-in
            result = booking.action_checkin_pt_slot()
            
            if result.get('success'):
                return {
                    'success': True,
                    'booking': self._format_booking_data(booking),
                    'member': result.get('member'),
                    'required_fitness_package': result.get('required_fitness_package', False),
                    'message': 'Member checked in successfully'
                }
            else:
                return self._error_response(result.get('message', 'Check-in failed'), 400)
            
        except ValueError as e:
            return self._error_response(str(e), 400)
        except ValidationError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error checking in member: {e}")
            return self._error_response(f"Failed to check in member: {str(e)}", 500)

    @http.route('/amore/api/personal-training/sessions', type='http', auth='none', methods=['GET'], csrf=False)
    def get_sessions(self, **kw):
        """
        Get all personal trainer sessions (booked and/or not booked)
        
        Parameters:
        -----------
        booked_status (string, optional): Filter by booking status
            - 'booked': Only return sessions that are booked (partner_id is set)
            - 'not_booked': Only return sessions that are not booked (partner_id is False and state is 'open')
            - 'all' or not provided: Return all sessions regardless of booking status
        trainer_id (int, optional): Filter by specific trainer ID
        date_from (string, required): Start date filter in ISO format (e.g., "2024-01-01T00:00:00Z")
            - Automatically adjusted to today - 30 days if more than 30 days in the past
        date_to (string, required): End date filter in ISO format (e.g., "2024-12-31T23:59:59Z")
            - Automatically adjusted to today + 30 days if more than 30 days in the future
        state (string, optional): Filter by booking state (open, book, absent, checked_in, complete, cancelled)
        company_id (int, optional): Filter by company/branch ID
        
        Note: Date range is limited to 30 days in the past and 30 days in the future from today.
              If provided dates exceed these limits, they are automatically adjusted.
        
        Response:
        ---------
        {
            "success": true,
            "sessions": [
                {
                    "id": 123,
                    "trainer_id": 45,
                    "trainer_name": "John Trainer",
                    "member_id": 67,
                    "member_name": "Jane Member",
                    "membership_number": "MEM001",
                    "start_datetime": "2024-01-15T14:00:00",
                    "end_datetime": "2024-01-15T15:00:00",
                    "state": "book",
                    "booking_date": "2024-01-15",
                    "company_id": 1,
                    "company_name": "Main Company",
                    "is_booked": true
                },
                {
                    "id": 124,
                    "trainer_id": 45,
                    "trainer_name": "John Trainer",
                    "member_id": null,
                    "member_name": null,
                    "membership_number": null,
                    "start_datetime": "2024-01-15T16:00:00",
                    "end_datetime": "2024-01-15T17:00:00",
                    "state": "open",
                    "booking_date": "2024-01-15",
                    "company_id": 1,
                    "company_name": "Main Company",
                    "is_booked": false
                }
            ],
            "count": 2,
            "booked_count": 1,
            "not_booked_count": 1,
            "message": "Found 2 sessions"
        }
        
        Error Response:
        --------------
        {
            "success": false,
            "error": "Invalid booked_status. Must be 'booked', 'not_booked', or 'all'",
            "status_code": 400
        }
        """
        err = self._check_api_key()
        if err:
            return err
        
        try:
            data = kw
            booked_status = data.get('booked_status', 'all')
            trainer_id = data.get('trainer_id')
            start_date = data.get('date_from')
            end_date = data.get('date_to')
            state = data.get('state')
            company_id = data.get('company_id')
            
            # Validate booked_status
            if booked_status not in ['booked', 'not_booked', 'all']:
                return self._error_response("Invalid booked_status. Must be 'booked', 'not_booked', or 'all'", 400)
            
            # Validate required date fields
            if not start_date:
                return self._error_response("date_from is required", 400)
            if not end_date:
                return self._error_response("date_to is required", 400)
            
            # Parse date fields
            try:
                start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            except ValueError:
                return self._error_response("date_from must be in ISO format (e.g., '2024-01-01T00:00:00Z')", 400)
            
            try:
                end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            except ValueError:
                return self._error_response("date_to must be in ISO format (e.g., '2024-12-31T23:59:59Z')", 400)
            
            # Get today's date (start of day)
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            
            # Calculate 30-day limits
            min_date = today - relativedelta(days=30)  # 30 days in the past
            max_date = today + relativedelta(days=30)  # 30 days in the future
            
            # Adjust date_from if it's more than 30 days in the past
            if start_date < min_date:
                start_date = min_date
            
            # Adjust date_to if it's more than 30 days in the future
            if end_date > max_date:
                end_date = max_date
            
            # Validate that end_date is not before start_date
            if end_date < start_date:
                return self._error_response("date_to must be on or after date_from", 400)
            
            # Build domain for search
            domain = []
            
            # Filter by booked status
            if booked_status == 'booked':
                domain.append(('partner_id', '!=', False))  # Has a member assigned
            elif booked_status == 'not_booked':
                domain.append(('partner_id', '=', False))  # No member assigned
                domain.append(('state', '=', 'open'))  # Must be available
            
            # Filter by trainer
            if trainer_id:
                try:
                    trainer_id = int(trainer_id)
                    domain.append(('trainer_id', '=', trainer_id))
                except (TypeError, ValueError):
                    return self._error_response("trainer_id must be an integer", 400)
            
            # Filter by date range (using adjusted dates)
            domain.append(('datetime_start', '>=', start_date))
            domain.append(('datetime_start', '<=', end_date))
            
            # Filter by state
            if state:
                valid_states = ['open', 'book', 'absent', 'checked_in', 'complete', 'cancelled']
                if state not in valid_states:
                    return self._error_response(f"Invalid state. Must be one of: {', '.join(valid_states)}", 400)
                domain.append(('state', '=', state))
            
            # Filter by company
            if company_id:
                try:
                    company_id = int(company_id)
                    domain.append(('company_id', '=', company_id))
                except (TypeError, ValueError):
                    return self._error_response("company_id must be an integer", 400)
            
            # Search for bookings
            bookings = request.env['trainer.booking'].sudo().search(domain, order='datetime_start desc')
            
            # Format booking data and add is_booked flag
            sessions = []
            booked_count = 0
            not_booked_count = 0
            
            for booking in bookings:
                booking_data = self._format_booking_data(booking)
                # Add is_booked flag
                is_booked = bool(booking.partner_id)
                booking_data['is_booked'] = is_booked
                
                sessions.append(booking_data)
                
                if is_booked:
                    booked_count += 1
                else:
                    not_booked_count += 1

            return request.make_json_response({
                'success': True,
                'sessions': sessions,
                # 'count': len(sessions),
                'booked_count': booked_count,
                # 'not_booked_count': not_booked_count,
                'message': f'Found {len(sessions)} sessions'
            })

        except ValueError as e:
            return self._error_response(str(e), 400)
        except Exception as e:
            _logger.error(f"Error getting sessions: {e}")
            return self._error_response(f"Failed to get sessions: {str(e)}", 500)
