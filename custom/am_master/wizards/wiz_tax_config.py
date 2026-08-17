from odoo import api, fields, models
import logging
_logger = logging.getLogger(__name__)


class WizTaxConfigLine(models.TransientModel):
    _name = 'wiz.tax.config.line'
    _description = 'Tax Config Line'

    wiz_id = fields.Many2one('wiz.tax.config', 'Wizard', ondelete='cascade')
    company_id = fields.Many2one('res.company', 'Company', readonly=True)
    company = fields.Integer('Company ID')
    tax_id = fields.Many2one(
        'account.tax',
        'Default Sales Tax',
        domain="[('type_tax_use', '=', 'sale'), ('company_id', '=', company_id)]",
    )


class WizTaxConfig(models.TransientModel):
    _name = 'wiz.tax.config'
    _description = 'Tax Configuration Wizard'

    line_ids = fields.One2many('wiz.tax.config.line', 'wiz_id', 'Companies')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'line_ids' in fields_list:
            companies = self.env['res.company'].sudo().search([], order='name')
            res['line_ids'] = [
                (0, 0, {
                    'company_id': c.id,
                    'company': c.id,
                    'tax_id': c.account_sale_tax_id.id or False,
                })
                for c in companies
            ]
        return res

    def action_confirm(self):
        self.ensure_one()
        all_products = self.env['product.template'].sudo().with_context(active_test=False).search([])
        all_products.write({'taxes_id': [(5, 0, 0)]})
        for line in self.line_ids:
            # Find every sales tax that currently belongs to this company so we can
            # strip them all out before applying the new setting.
            company_sales_taxes = self.env['account.tax'].sudo().search([
                ('type_tax_use', '=', 'sale'),
                ('company_id', '=', line.company_id.id),
            ])

            line_company_id = self.env['res.company'].sudo().browse(line.company)
            line_company_id.write({'account_sale_tax_id': line.tax_id.id if line.tax_id else False})

            # Build the Many2many commands:
            #   (4, id) → link (add)
            cmds = []
            if line.tax_id:
                cmds.append((4, line.tax_id.id))

            if cmds:
                # Switch to the line's company context so Odoo's multi-company
                # check allows writing taxes that belong to that company.
                all_products.sudo().with_company(line.company_id).write({'taxes_id': cmds})

        return {'type': 'ir.actions.act_window_close'}

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}
