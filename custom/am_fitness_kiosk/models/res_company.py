# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
import logging
from geopy.distance import geodesic

_logger = logging.getLogger(__name__)


class Company(models.Model):
	_inherit = 'res.company'

	latitude = fields.Float(string='Latitude', digits=(16, 8))
	longitude = fields.Float(string='Longitude', digits=(16, 8))
	kiosk_late_class_grace_minutes = fields.Integer(
		string='Late-class Grace (minutes)', default=10
	)
	kiosk_allow_gym_lifetime_minutes = fields.Integer(
		string='Allow Gym Lifetime (minutes)', default=10
	)
	kiosk_package_warning_percent = fields.Integer(
		string='Package Warning (%)', default=75
	)
	kiosk_locker_warning_percent = fields.Integer(
		string='Locker Remaining Warning (%)', default=10
	)

	@api.constrains(
		'kiosk_package_warning_percent',
		'kiosk_locker_warning_percent',
	)
	def _check_kiosk_warning_percentages(self):
		for company in self:
			if not 0 <= company.kiosk_package_warning_percent <= 100:
				raise ValidationError(
					_("Package warning percentage must be between 0 and 100.")
				)
			if not 0 <= company.kiosk_locker_warning_percent <= 100:
				raise ValidationError(
					_("Locker warning percentage must be between 0 and 100.")
				)

	@api.constrains(
		'kiosk_late_class_grace_minutes',
		'kiosk_allow_gym_lifetime_minutes',
	)
	def _check_kiosk_timing_settings(self):
		for company in self:
			if company.kiosk_late_class_grace_minutes < 0:
				raise ValidationError(
					_("Late-class grace cannot be negative.")
				)
			if company.kiosk_allow_gym_lifetime_minutes <= 0:
				raise ValidationError(
					_("Allow Gym lifetime must be greater than zero.")
				)

	def calculate_distance(self, lat, lon):
		self.ensure_one()

		if not self.latitude or not self.longitude:
			return None

		company_coords = (self.latitude, self.longitude)
		other_coords = (lat, lon)

		distance = geodesic(company_coords, other_coords).meters

		return distance
