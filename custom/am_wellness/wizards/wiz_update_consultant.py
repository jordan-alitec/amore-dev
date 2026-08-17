from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging
from datetime import datetime, timedelta

_logger = logging.getLogger(__name__)


class WizUpdateConsultant(models.TransientModel):
	_name = 'wiz.update.consultant'
	_description = 'Update Consultant/Follow up'

	consultant_id = fields.Many2one('hr.employee', string='Consultant')
	follow_up_id = fields.Many2one('hr.employee', string='Follow up')
	service_booking_ids = fields.Many2many('service.booking', string='Bookings')

	@api.model
	def default_get(self, fields):
		res = super().default_get(fields)
		if self.env.context.get('default_service_booking_ids'):
			res['service_booking_ids'] = [(6, 0, self.env.context['default_service_booking_ids'])]
		return res

	def confirm(self):
		if not self.service_booking_ids:
			return {'type': 'ir.actions.act_window_close'}

		odoobot = self.env.ref('base.user_root')
		vals = {}

		if self.consultant_id:
			vals['consultant_id'] = self.consultant_id.id
		if self.follow_up_id:
			vals['follow_up_id'] = self.follow_up_id.id

		if vals:
			self.service_booking_ids.with_user(odoobot).write(vals)

		return {'type': 'ir.actions.act_window_close'}