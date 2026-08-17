from odoo import fields, models


class WizUpdateDeduction(models.TransientModel):
    _name = 'wiz.update.deduction'
    _description = 'Update Deduction Wizard'

    therapy_id = fields.Many2one('therapy.order', 'Therapy Order', required=True)
    line_ids = fields.One2many('wiz.update.deduction.line', 'wiz_id', 'Lines')

    def button_close(self):
        return {'type': 'ir.actions.act_window_close'}


class WizUpdateDeductionLine(models.TransientModel):
    _name = 'wiz.update.deduction.line'
    _description = 'Update Deduction Wizard Line'

    wiz_id = fields.Many2one('wiz.update.deduction', 'Wizard', required=True, ondelete='cascade')
    therapy_line_id = fields.Many2one('therapy.order.line', 'Therapy Line')
    product_activity_id = fields.Many2one(
        related='therapy_line_id.product_activity_id',
        string='Service Code',
        readonly=True,
    )
    qty = fields.Float(related='therapy_line_id.qty', string='Qty', readonly=True)
    package_ref = fields.Char(related='therapy_line_id.package_ref', string='Package Ref', readonly=True)

    def button_deduction_change_select(self):
        self.ensure_one()
        line_vals = self.therapy_line_id._get_applicable_package_vals()
        wiz_id = self.env['wiz.update.deduction.package.select'].create({
            'therapy_line_id': self.therapy_line_id.id,
            'wiz_update_line_id': self.id,
            'line_ids': line_vals,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Select Replacement Package',
            'view_mode': 'form',
            'res_model': 'wiz.update.deduction.package.select',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wiz_id.id,
        }
