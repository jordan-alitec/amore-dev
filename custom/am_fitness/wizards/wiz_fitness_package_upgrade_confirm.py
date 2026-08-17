from odoo import api, fields, models
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)


class WizFitnessPackageUpgradeConfirm(models.TransientModel):
    _name = 'wiz.fitness.package.upgrade.confirm'
    _description = 'Wizard to Confirm Fitness Package Upgrade'

    service_package_id = fields.Many2one('service.package', 'Package to Upgrade', required=True, readonly=True)
    partner_id = fields.Many2one('res.partner', 'Member', related='service_package_id.partner_id', readonly=True)
    current_product_id = fields.Many2one('product.product', 'Current Product', 
                                         related='service_package_id.product_id', readonly=True)
    
    # Target product for Multi-Branch
    target_product_id = fields.Many2one('product.product', 'Target Product', 
                                        compute='_compute_upgrade_details', readonly=True)
    
    # Display fields for confirmation
    remaining_months = fields.Integer('Remaining Months', compute='_compute_upgrade_details', readonly=True)
    upgrade_unit_price_per_month = fields.Float('Upgrade Unit Price per Month', compute='_compute_upgrade_details', readonly=True)
    upgrade_price = fields.Float('Upgrade Price', compute='_compute_upgrade_details', readonly=True)
    admin_fee = fields.Float('Admin Fee')
    total_price = fields.Float('Total Price', compute='_compute_total_price', readonly=True)

    @api.depends('service_package_id')
    def _compute_upgrade_details(self):
        for rec in self:
            package = rec.service_package_id
            if not package:
                rec.target_product_id = False
                rec.remaining_months = 0
                rec.upgrade_unit_price_per_month = 0.0
                rec.upgrade_price = 0.0
                continue

            # Target product
            if package.product_id.multi_branch_product_tmpl_id:
                rec.target_product_id = package.product_id.multi_branch_product_tmpl_id.product_variant_id
            else:
                rec.target_product_id = False

            # Get upgrade fee product
            upgrade_fee_product_id = self.env['ir.config_parameter'].sudo().get_param('fitness.upgrade.fee')
            upgrade_fee_product = None
            if upgrade_fee_product_id:
                upgrade_fee_product = self.env['product.product'].browse(int(upgrade_fee_product_id))
                if not upgrade_fee_product.exists():
                    upgrade_fee_product = None

            # Calculate remaining months (round UP) - always use expiry_date
            reference_date = package.extended_date
            if reference_date:
                diff = relativedelta(reference_date, fields.Date.today())
                months = diff.years * 12 + diff.months
                if diff.days > 0:
                    months += 1
                rec.remaining_months = max(months, 0)
            else:
                rec.remaining_months = 0

            # upgrade_fee × remaining_months
            if upgrade_fee_product:
                rec.upgrade_price = upgrade_fee_product.list_price * rec.remaining_months
                rec.upgrade_unit_price_per_month = upgrade_fee_product.list_price
            else:
                rec.upgrade_price = 0.0
                rec.upgrade_unit_price_per_month = 0.0

    @api.depends('upgrade_price', 'admin_fee')
    def _compute_total_price(self):
        for rec in self:
            rec.total_price = rec.upgrade_price + rec.admin_fee

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'admin_fee' in fields_list:
            admin_fee_product_id = self.env['ir.config_parameter'].sudo().get_param('fitness.upgrade.admin.fee')
            if admin_fee_product_id:
                admin_fee_product = self.env['product.product'].browse(int(admin_fee_product_id))
                res['admin_fee'] = admin_fee_product.list_price if admin_fee_product.exists() else 0.0
            else:
                res['admin_fee'] = 0.0
        return res

    def action_confirm_upgrade(self):
        """Confirm and execute the package upgrade by calling the service package method"""
        self.ensure_one()
        return self.service_package_id.execute_upgrade(admin_fee=self.admin_fee)
