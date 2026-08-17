# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from datetime import datetime
import logging
import pytz

_logger = logging.getLogger(__name__)

MIN_DISTANCE = 10 		# 10 meters


class ClassBooking(models.Model):
	_inherit = 'class.booking'

	checked_in = fields.Boolean('Checked In', compute='_compute_checked_in')
	checkin_latitude = fields.Float('Check-in Latitude', digits=(16, 8), default=0)
	checkin_longitude = fields.Float('Check-in Longitude', digits=(16, 8), default=0)
	checkin_distance = fields.Float('Check-in Distance (km)', digits=(16, 2), readonly=True)

	@api.depends('state')
	def _compute_checked_in(self):
		"""Compute if the booking is checked in based on state"""
		for record in self:
			record.checked_in = record.state == 'attended'

	@api.model
	def auto_checkin_all_member_activities(self, member_number, latitude=None, longitude=None):
		"""
		Comprehensive method to automatically check in all member activities (classes, PT, gym) in one operation.
		This is the new streamlined flow that eliminates manual selection.
		
		Args:
			member_number (str): Member's membership number
			latitude (float): Check-in latitude coordinate
			longitude (float): Check-in longitude coordinate
			
		Returns:
			dict: Complete check-in results for all activities
		"""
		# Validate location coordinates
		if latitude is None or longitude is None:
			return {
				'success': False,
				'error': 'Location coordinates are required for check-in.'
			}
		
		# Find partner by membership number
		partner = self.env['res.partner'].search([('membership', '=ilike', member_number)], limit=1)
		if not partner:
			return {
				'success': False,
				'error': 'Member not found. Please check your membership number.'
			}

		# Check location distance validity
		distance_result = self._check_location_distance(latitude, longitude)
		if not distance_result['is_valid']:
			return {
				'success': False,
				'error': f'You are too far from the check-in location. Distance: {distance_result["distance"]:.2f} meters',
				'distance': distance_result['distance']
			}

		# Get time period for the legacy, display-only activity projection.
		start_datetime, end_datetime = self.env['class.period'].now_period()
		has_display_period = start_datetime != -1 and end_datetime != -1
		now = datetime.now()

		now_utc = pytz.UTC.localize(now) if now.tzinfo is None else now
		now_company_tz = now_utc.astimezone(pytz.timezone(self.env.company.partner_id.tz or 'UTC'))
		formatted_datetime = now_company_tz.strftime('%d/%m/%Y %I:%M %p')

		# Initialize results
		results = {
			'success': True,
			'partner': {
				'id': partner.id,
				'name': partner.name,
			},
			'check_in_time': formatted_datetime,
			'activities_processed': [],
			'total_checked_in': 0,
			'warnings': [],
			'distance': distance_result['distance']
		}

		# NEW APPROACH: Always create member.checkin record for kiosk check-ins
		# This ensures all kiosk check-ins are tracked in the member.checkin model
		try:
			checkin_model = self.env['member.checkin']
			branch = checkin_model._resolve_member_branch(partner)
			checkin_result = checkin_model.submit_kiosk_scan(
				partner,
				branch,
				scan_at=fields.Datetime.now(),
			)
			checkin = checkin_model.search(
				[('checkin_uuid', '=', checkin_result.get('checkin_id'))],
				limit=1,
			)
			if not checkin or checkin_result.get('status') != 'success':
				raise UserError('Check-in is not allowed.')
			
			# Always show ALL bookings for the session, regardless of check-in type
			# This gives members visibility into all their activities for the day
			
			# Get all class bookings for the session
			class_results = (
				self._get_class_booking_details(partner.id, start_datetime, end_datetime)
				if has_display_period else {'bookings': [], 'warnings': []}
			)
			results['activities_processed'].extend(class_results['bookings'])
			if class_results['warnings']:
				results['warnings'].extend(class_results['warnings'])
			
			# Get all service bookings for the session
			service_results = (
				self._get_pt_booking_details(partner.id, start_datetime, end_datetime)
				if has_display_period else {'bookings': [], 'warnings': []}
			)
			results['activities_processed'].extend(service_results['bookings'])
			if service_results['warnings']:
				results['warnings'].extend(service_results['warnings'])
			
			# If no bookings found, add general gym access
			if not class_results['bookings'] and not service_results['bookings']:
				results['activities_processed'].append({
					'type': 'gym',
					'id': checkin.id,
					'name': 'General Gym Access',
					'datetime': formatted_datetime,
					'status': 'checked_in'
				})
			
			# Count successful check-ins
			results['total_checked_in'] += 1
				
		except Exception as error:
			_logger.error("Legacy kiosk check-in failed (%s)", type(error).__name__)
			results['success'] = False
			results['error'] = 'Check-in could not be completed.'
			return results

		# Set summary message
		total_activities = len(results['activities_processed'])
		if results['total_checked_in'] > 0:
			summary_parts = [f"Found {total_activities} activities, checked in {results['total_checked_in']}"]
			if results.get('already_checked_in', 0) > 0:
				summary_parts.append(f"{results['already_checked_in']} already checked in")
			results['summary'] = ", ".join(summary_parts)
		else:
			if total_activities > 0:
				results['summary'] = f"Found {total_activities} activities, none available for check-in"
			else:
				results['summary'] = "No activities found for this period"
			if not results['warnings']:
				results['warnings'].append("No bookings or gym packages found for today")
		return results

	# Legacy display helper retained for compatibility.
	def _auto_checkin_class_bookings(self, partner_id, start_time, end_time, latitude, longitude):
		"""
		DEPRECATED: This method is kept for backward compatibility
		The canonical orchestration owns every domain effect.
		"""
		return {'bookings': [], 'checked_in_count': 0, 'already_checked_in_count': 0, 'warnings': []}

	def _get_class_booking_details(self, partner_id, start_time, end_time):
		"""
		Get class booking details for display in kiosk results
		Shows ALL bookings for the session regardless of state
		
		Returns:
			dict: Results with class booking details
		"""
		bookings = self.search([
			('partner_id', '=', partner_id),
			('class_start_datetime', '>=', start_time),
			('class_start_datetime', '<=', end_time),
			('state', 'in', ['booked', 'waiting_list', 'show_up', 'attended'])
		])
	

		results = {
			'bookings': [],
			'warnings': []
		}

		tz = pytz.timezone(self.env.company.partner_id.tz or 'UTC')

		for booking in bookings:
			try:
				# Format datetime for display
				class_datetime_utc = booking.class_start_datetime
				if class_datetime_utc:
					class_datetime_utc = pytz.UTC.localize(class_datetime_utc) if class_datetime_utc.tzinfo is None else class_datetime_utc
					class_datetime_sg = class_datetime_utc.astimezone(tz)
					formatted_datetime = class_datetime_sg.strftime('%I:%M %p')
				else:
					formatted_datetime = ''

				# Determine status based on booking state
				status_mapping = {
					'booked': 'booked',
					'waiting_list': 'waiting',
					'show_up': 'checked_in',
					'attended': 'attended',
					'cancelled': 'cancelled',
					'trainer_cancelled': 'cancelled',
					'forfeited': 'forfeited'
				}
				status = status_mapping.get(booking.state, booking.state)

				activity_data = {
					'type': 'class',
					'id': booking.id,
					'name': booking.class_schedule_id.class_id.name,
					'instructor': booking.class_schedule_id.instructor_id.display_name,
					'studio': booking.class_schedule_id.studio_id.name,
					'datetime': formatted_datetime,
					'status': status
				}

				results['bookings'].append(activity_data)

			except Exception as error:
				_logger.error("Legacy class projection failed (%s)", type(error).__name__)
				results['warnings'].append("A class booking could not be displayed.")

		return results

	def _get_pt_booking_details(self, partner_id, start_time, end_time):
		# Legacy method - kept for backward compatibility but not used in new flow (_get_service_booking_details)
		"""
		Get service booking details for display in kiosk results
		Shows ALL service bookings for the session regardless of state
		
		Returns:
			dict: Results with service booking details
		"""
		trainer_bookings = self.env['trainer.booking'].search([
			('partner_id', '=', partner_id),
			('datetime_start', '>=', start_time),
			('datetime_start', '<=', end_time),
			('state', 'not in', ['cancelled', 'absent'])
		])

		results = {
			'bookings': [],
			'warnings': []
		}

		for booking in trainer_bookings:
			try:
				# Determine status based on service booking state
				status_mapping = {
					'book': 'Confirmed',
					'absent': 'No Show',
					'checked_in': 'Checked In',
					'cancelled': 'Cancelled',
					'complete': 'Completed'
				}
				status = status_mapping.get(booking.state)

				activity_data = {
					'type': 'trainer',
					'id': booking.id,
					'name': f"Personal Trainer",
					'instructor': f"{booking.trainer_id.name}",
					'datetime': pytz.utc.localize(booking.datetime_start).astimezone(
						pytz.timezone(self.env.user.tz or 'UTC')).strftime('%d/%m/%Y %I:%M %p'),
					'status': status
				}

				results['bookings'].append(activity_data)

			except Exception as error:
				_logger.error("Legacy service projection failed (%s)", type(error).__name__)
				results['warnings'].append("A service booking could not be displayed.")

		return results

	@api.model
	def get_kiosk_member_data(self, member_number, latitude=None, longitude=None):
		"""
		Legacy method: Get all member data required for kiosk operations in a single call.
		Note: This method is kept for backward compatibility but auto_checkin_all_member_activities is preferred for the new flow.
		"""
		# Validate location coordinates
		if latitude is None or longitude is None:
			return {
				'success': False,
				'error': 'Location coordinates are required for check-in.'
			}
		
		# Find partner by membership number
		partner = self.env['res.partner'].search([('membership', '=ilike', member_number)], limit=1)
		if not partner:
			return {
				'success': False,
				'error': 'Member not found. Please check your membership number.'
			}

		# Check location distance validity
		distance_result = self._check_location_distance(latitude, longitude)
		if not distance_result['is_valid']:
			return {
				'success': False,
				'error': f'You are too far from the check-in location. Distance: {distance_result["distance"]:.2f} meters',
				'distance': distance_result['distance']
			}

		# Get time period for filtering bookings
		sg_tz = pytz.timezone('Asia/Singapore')
		start_datetime, end_datetime = self.env['class.period'].now_period()
		now = datetime.now()

		# Fetch class bookings
		class_bookings = self._get_member_class_bookings(partner.id, start_datetime, end_datetime, sg_tz)
		
		# Fetch gym package information
		gym_package = partner.get_single_gym_package()
		
		# Fetch trainer bookings
		trainer_bookings = self._get_member_trainer_bookings(partner.id, start_datetime, end_datetime)

		return {
			'success': True,
			'partner': {
				'id': partner.id,
				'name': partner.name,
			},
			'bookings': class_bookings,
			'gym_package': gym_package,
			'trainer_bookings': trainer_bookings,
			'location_valid': True,
			'distance': distance_result['distance']
		}

	def _check_location_distance(self, latitude, longitude):
		"""
		Check if the provided coordinates are within acceptable distance from company location.
		
		Args:
			latitude (float): Check-in latitude
			longitude (float): Check-in longitude
			
		Returns:
			dict: Distance validation result
		"""
		company = self.env.company
		distance = company.calculate_distance(latitude, longitude)

		return {
			'distance': distance,
			'min_distance': MIN_DISTANCE,
			'is_valid': distance is not None and distance <= MIN_DISTANCE
		}

	def _get_member_class_bookings(self, partner_id, start_time, end_time, timezone):
		"""
		Get formatted class bookings for a member within the specified time period.
		
		Args:
			partner_id (int): Partner/member ID
			start_time (datetime): Start time filter
			end_time (datetime): End time filter
			timezone: Timezone for formatting dates
			
		Returns:
			list: Formatted class booking data
		"""


		bookings = self.search([
			('partner_id', '=', partner_id),
			('class_start_datetime', '>=', start_time),
			('class_start_datetime', '<=', end_time),
			('state', '=', 'booked')
		])

		booking_list = []
		for booking in bookings:
			# Format datetime for display
			class_datetime_utc = booking.class_start_datetime
			if class_datetime_utc:
				class_datetime_utc = pytz.UTC.localize(
					class_datetime_utc) if class_datetime_utc.tzinfo is None else class_datetime_utc
				class_datetime_sg = class_datetime_utc.astimezone(timezone)
				formatted_datetime = class_datetime_sg.strftime('%d/%m/%Y %I:%M %p')
			else:
				formatted_datetime = ''

			booking_list.append({
				'id': booking.id,
				'class_datetime': formatted_datetime,
				'class_name': booking.class_schedule_id.class_id.name,
			})

		return booking_list

	def _get_member_trainer_bookings(self, partner_id, start_time, end_time):
		"""
		Get trainer bookings for a member within the specified time period.
		
		Args:
			partner_id (int): Partner/member ID
			start_time (datetime): Start time filter
			end_time (datetime): End time filter
			
		Returns:
			list: Formatted trainer booking data
		"""
		trainer_bookings = self.env['trainer.booking'].search([
			('partner_id', '=', partner_id),
			('state', '=', 'book'),
			('datetime_start', '>=', start_time),
			('datetime_start', '<=', end_time),
		])

		booking_list = []
		for booking in trainer_bookings:
			booking_list.append({
				'trainer_name': booking.trainer_id.name,
				'id': booking.id,
				'start_time': pytz.utc.localize(booking.datetime_start).astimezone(pytz.timezone(self.env.user.tz)),
				'end_time': pytz.utc.localize(booking.datetime_end).astimezone(pytz.timezone(self.env.user.tz)),
				'state': booking.state,
			})

		return booking_list

	@api.model
	def get_member_bookings(self, member_number):
		"""
		Legacy method: Get all valid bookings for a member.
		Note: This method is kept for backward compatibility but auto_checkin_all_member_activities is preferred.
		"""
		partner = self.env['res.partner'].search([('membership', '=ilike', member_number)], limit=1)
		if not partner:
			return {
				'warning': 'Member not found. Please check your membership number.'
			}

		sg_tz = pytz.timezone('Asia/Singapore')
		start_datetime, end_datetime = self.env['class.period'].now_period()
		now = datetime.now()
		
		# Use the new helper method
		bookings_data = self._get_member_class_bookings(partner.id, now, end_datetime, sg_tz)

		return {
			'success': True,
			'partner': {
				'id': partner.id,
				'name': partner.name,
			},
			'bookings': bookings_data
		}

	def process_checkin(self, latitude=None, longitude=None):
		"""
		Process check-in for a specific class booking.
		
		Args:
			latitude (float): Check-in latitude coordinate
			longitude (float): Check-in longitude coordinate
			
		Returns:
			dict: Check-in result with success status and any warnings
		"""
		self.ensure_one()
		if latitude is None or longitude is None:
			return {'warning': 'Location coordinates are required for check-in.'}

		distance_result = self._check_location_distance(latitude, longitude)
		if not distance_result['is_valid']:
			raise UserError(f'You are too far from the check-in location. Distance: {distance_result["distance"]:.2f} meters')

		checkin_model = self.env['member.checkin']
		branch = checkin_model._resolve_member_branch(self.partner_id)
		result = checkin_model.submit_kiosk_scan(
			self.partner_id, branch, scan_at=fields.Datetime.now()
		)
		if result.get('status') != 'success':
			return {'warning': result.get('message') or 'Check-in is not allowed.'}

		return {
			'success': True,
			'member': {
				'name': self.partner_id.name,
				'partner_id': self.partner_id.id
			},
		}

	@api.model
	def check_in_all_bookings(self, partner_id, latitude=None, longitude=None):
		"""
		Check in all valid bookings for a member at once.
		
		Args:
			partner_id (int): Member's partner ID
			latitude (float): Check-in latitude coordinate
			longitude (float): Check-in longitude coordinate
			
		Returns:
			dict: Bulk check-in result with success count and any warnings
		"""
		if not partner_id:
			return {
				'success': False,
				'warning': 'Member information not found'
			}

		if latitude is None or longitude is None:
			return {'warning': 'Location coordinates are required for check-in.'}

		partner = self.env['res.partner'].browse(partner_id).exists()
		if not partner:
			return {
				'success': False,
				'warning': 'Member information not found'
			}
		checkin_model = self.env['member.checkin']
		branch = checkin_model._resolve_member_branch(partner)
		result = checkin_model.submit_kiosk_scan(
			partner, branch, scan_at=fields.Datetime.now()
		)
		if result.get('status') != 'success':
			return {
				'success': False,
				'warning': result.get('message') or 'Check-in is not allowed.'
			}

		return {
			'success': True,
			'member': {
				'name': partner.name,
				'partner_id': partner.id
			},
			'booking': {'name': 'All Eligible Activities'},
			'warning': None
		}

	def check_location_distance(self, latitude, longitude):
		"""
		Legacy method: Check location distance for a single booking.
		Note: This method is kept for backward compatibility but _check_location_distance is preferred.
		"""
		self.ensure_one()
		return self._check_location_distance(latitude, longitude)


class TrainerBooking(models.Model):
	_inherit = 'trainer.booking'

	def _terminal_backdoor_checkin(self):
		self.ensure_one()
		booking = self
		member = booking.partner_id
		branch = booking.company_id
		checkin_model = self.env['member.checkin']

		def effect(checkin, scan_at):
			processed, pt_usage, gym_entry, fitness_usage = (
				member.with_company(branch)._process_trainer_booking_checkin_with_gym(
					booking.with_company(branch), checkin, scan_at
				)
			)
			if not processed:
				raise ValidationError('The PT booking cannot be checked in.')
			if booking.state == 'checked_in':
				booking.state = 'complete'
			usages = self.env['package.usage']
			if pt_usage:
				usages |= pt_usage
			if fitness_usage:
				usages |= fitness_usage
			values = {'trainer_booking_ids': [(6, 0, booking.ids)]}
			if usages:
				values['package_usage_ids'] = [(6, 0, usages.ids)]
			if gym_entry:
				values['gym_entry_log_id'] = gym_entry.id
			return values

		checkin = checkin_model._record_manual_terminal(
			member, branch, 'pt', effect, scan_at=fields.Datetime.now()
		)
		return checkin.state == 'success'
