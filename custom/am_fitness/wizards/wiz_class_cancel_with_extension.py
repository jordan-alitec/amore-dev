from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class WizClassCancelWithExtension(models.TransientModel):
    _name = 'wiz.class.cancel.with.extension'
    _description = 'Cancel Class with Package Extensions'

    class_schedule_id = fields.Many2one('class.schedule', string='Class Schedule', required=True, readonly=True)
    create_extension = fields.Boolean(string='Create Extension', default=False)
    
    reason = fields.Text(string='Reason')

    def action_confirm(self):
        self.ensure_one()
        schedule = self.class_schedule_id
        if not schedule:
            raise ValidationError('Invalid class schedule')
        schedule._cancel_class(self.reason, extension=self.create_extension)
        return {'type': 'ir.actions.client', 'tag': 'reload'}



