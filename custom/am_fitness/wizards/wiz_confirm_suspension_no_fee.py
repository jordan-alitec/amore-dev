from odoo import fields, models


class WizConfirmSuspensionNoFee(models.TransientModel):
    _name = 'wiz.confirm.suspension.no.fee'
    _description = 'Confirm Suspension Without Fee'

    package_suspension_id = fields.Many2one('package.suspension', required=True, ondelete='cascade')

    def action_confirm(self):
        self.ensure_one()
        suspension = self.package_suspension_id
        suspension._execute_suspension(test_mode=False)
        suspension.state = 'done'
        return {'type': 'ir.actions.act_window_close'}
