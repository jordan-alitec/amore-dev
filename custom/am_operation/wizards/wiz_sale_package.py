from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class WizSalePackage(models.TransientModel):
    _name = 'wiz.sale.package'
    _description = 'Select package for Sale Order'

    sale_id = fields.Many2one('sale.order', 'Sale Order')
    line_ids = fields.One2many('wiz.filtered.product', 'wiz_id', 'Packages')
    keyword = fields.Char('Search')
    search_type = fields.Selection([('product', 'Product'), ('service', 'Service')], 'Search Type', default='service')

    def _update_line_ids(self):
        domain = self.sale_id._package_pre_domain_default()
        if self.keyword:
            domain.append('|')
            domain.append(('default_code', 'ilike', self.keyword))
            domain.append(('name', 'ilike', self.keyword))

        if self.search_type == 'product':
            domain.append(('detailed_type', 'in', ['product', 'consu']))
        else:
            domain.append(('detailed_type', '=', 'service'))
        return self.sale_id.open_select_product_wizard(domain=domain, keyword=self.keyword, search_type=self.search_type)

    def reopen(self):
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Package',
            'view_mode': 'form',
            'res_model': 'wiz.sale.package',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': self.id
        }
        return action

    def action_search(self):
        return self._update_line_ids()
        # return self.reopen()



class WizFilteredProduct(models.TransientModel):
    _name = 'wiz.filtered.product'
    _description = 'Filtered Package'

    wiz_id = fields.Many2one('wiz.sale.package', 'Package Selection')
    product_id = fields.Many2one('product.product', 'Service Package')
    usage_branch_ids = fields.Many2many('res.company', string='Usage Branch')
    branch_required = fields.Boolean('Branch Required', compute='_compute_branch_required') # to be removed - no longer necessary
    branch_domain = fields.Binary('Branch Domain', compute='_compute_branch_required')

    @api.depends('product_id')
    def _compute_branch_required(self):
        for rec in self:
            product_id = rec.product_id
            rec.branch_required = product_id and product_id.division == 'fitness' and product_id.am_type == 'service' and product_id.use_company_ids
            if rec.branch_required:
                rec.branch_domain = [('id', 'in', rec.product_id.use_company_ids.ids)]
            else:
                rec.branch_domain = [(1,'=',1)]

    default_code = fields.Char('Code')
    name = fields.Char('Name')
    price = fields.Float('Price', readonly=True)
    qty = fields.Integer('Qty')

    def add_product(self):
        self.ensure_one()
        if self.branch_required and not self.usage_branch_ids:
            raise UserError('Please select a Branch.')

        if len(self.usage_branch_ids) > self.product_id.branch_max_select:
            raise UserError(f'You can select maximum {self.product_id.branch_max_select} branches for this product.')

        vals = self._prepare_vals_add_product()
        self.env['sale.order.line'].create(vals)

    def _prepare_vals_add_product(self):
        sequence = self.wiz_id.sale_id._get_next_seq()
        usage_branch = self.usage_branch_ids and [(4, br_id.id, 0) for br_id in self.usage_branch_ids] or False
        price = self.price
        name = len(self.usage_branch_ids) > 0 and f'{self.product_id.name}\n(Club(s): {", ".join(self.usage_branch_ids.mapped("name"))})' or self.product_id.name
        vals = {
            'order_id': self.wiz_id.sale_id.id,
            'sequence': sequence,
            'product_id': self.product_id.id,
            'product_uom_qty': self.qty,
            'name': name,
            'price_unit': price,
            'usage_branch_ids': usage_branch,
            }
        return vals



