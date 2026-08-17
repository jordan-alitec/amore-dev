from odoo import fields, models,api , _ 
from odoo.exceptions import UserError , ValidationError
from datetime import date, timedelta


class PeriodLock(models.Model):
	_name = "period.lock"
	_description = "Accounting Period Lock"
	_rec_name = "name_seq"

	name_seq = fields.Char(string="Period Reference" , index=True , copy=False , default=lambda self:_('New'))
	journal_id = fields.Many2many('account.journal', string='Accounting Journal', required=True)
	company_id = fields.Many2many('res.company', string='Company' , required=True , default=lambda self: self.env.company)
	from_date = fields.Date("From Date" , required=True)
	to_date = fields.Date("To Date" , required=True)
	state = fields.Selection([
		('draft' , 'Draft'),
		('locked' , 'Locked'),
		('unlocked' , 'Unlocked'),] , string="State" , tracking=True  , default="draft" , readonly="True") 



	@api.model
	def create(self , vals):
		if vals.get('name_seq',_('New')) == ('New'):
			vals['name_seq'] = self.env['ir.sequence'].next_by_code('period.lock.sequence')
			result = super(PeriodLock , self).create(vals)
			return result


	@api.constrains('from_date', 'to_date')
	def date_constrains(self):
		for rec in self:
			if rec.from_date > rec.to_date:
				raise ValidationError(_('To date is lesser than From Date. Kindly update to date'))

	
	
	def action_lock(self):

		for record in self:
			journal = self.env['period.lock'].search([('from_date' , '=' , record.from_date)])
			if journal:
				for j in journal:
					if j.id != record.id:
						raise UserError("Accounting period alreday created for this journal")
					self.write({'state': 'locked'})
			
			
	def action_unlock(self):
		return self.write({'state': 'unlocked'})

	def reset_draft(self):
		current_date = date.today()
		for rec in self:
			if current_date > rec.to_date:
				raise UserError(
					_("To date can not be less than current date. So accounting period lock can not be reset to Draft"))
			elif rec.to_date >= current_date:
				rec.write({'state': 'draft'})

