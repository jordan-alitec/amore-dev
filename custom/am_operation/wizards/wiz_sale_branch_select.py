from odoo import fields, models


class WizSaleBranchSelect(models.TransientModel):
    _name = 'wiz.sale.branch.select'
    _description = 'Select Branch for Package'

    filtered_product_id = fields.Many2one('sale.filtered.product', required=True)
    usage_branch_ids = fields.Many2many('res.company', string='Branch(es)')
    branch_domain = fields.Binary('Branch Domain', related='filtered_product_id.branch_domain')
    branch_max_select = fields.Integer(related='filtered_product_id.product_id.branch_max_select')

    def action_confirm(self):
        self.ensure_one()
        self.filtered_product_id.usage_branch_ids = self.usage_branch_ids
        self.filtered_product_id.add_product()
        return {'type': 'ir.actions.act_window_close'}
