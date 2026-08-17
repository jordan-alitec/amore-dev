from odoo import fields, models,api , _ 
from odoo.exceptions import UserError


class AccountMove(models.Model):
	_inherit = "account.move"

	@api.constrains('state', 'partner_id')
	def check_lock_users(self):
		user = self.env.user
		var = user.has_group('bi_accounting_period_lock.group_period_lock')
		if not var:
			am_date = self.env['period.lock'].search([('state', 'in', ['locked'])])
			for lock_id in am_date:
				lock_date = lock_id.from_date
				to_lock_date = lock_id.to_date
				if self.invoice_date and self.invoice_date >= lock_date and self.invoice_date <= to_lock_date:
					message = _("Account journal can not be posted from %s to %s for Customer Invoice") % (
						(lock_date), (to_lock_date))
					raise UserError(message)
