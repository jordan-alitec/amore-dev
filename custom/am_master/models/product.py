from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

AM_TYPE = [('service', 'Service Package'),
           ('credit', 'Credit Package'),
           ('combined', 'Combo Package'),
           ('booking', 'Session'),
           ('other', 'Other')]


class PackagePOSCategory(models.Model):
    _name = 'package.pos.category'
    _description = 'Package POS Category'
    _order = 'sequence,id'

    sequence = fields.Integer('Sequence')
    name = fields.Char('Name')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    am_type = fields.Selection(AM_TYPE, string='Package Type')
    is_trial = fields.Boolean('Is Trial')
    pos_categ_id = fields.Many2one('package.pos.category', 'POS Category')
    division = fields.Selection([('wellness', 'Wellness'),
                                 ('fitness', 'Fitness'),
                                 ('pt', 'Personal Trainer')], string='Division', help='used for discount calculation, and fitness class booking')
    brand_id = fields.Many2one('product.brand', 'Brand')
    color = fields.Char('Color')
    size = fields.Char('Size')
    is_event = fields.Boolean('Is Event', help='If enabled, this product will be exposed through the mobile event API.')

    # Mobile API control
    sync_to_mobile_api = fields.Boolean(
        string='Sync to Mobile API',
        help='If enabled, this product will be exposed through the mobile sales packages API.',
        default=False,
    )

    # Fields specific for Session product (am_type == 'booking')
    product_activity_id = fields.Many2one('product.activity', 'Service', ondelete='restrict')

    # Fields specific for Packages  (am_type == 'service' or 'credit')
    package_qty = fields.Integer('Package Qty')
    qty_unit = fields.Selection([('unit', 'Session(s)'),
                                 ('week', 'Week(s)'),
                                 ('month', 'Month(s)'),
                                 ('entry', 'Entry(ies)')], string='Qty Unit')
    sub_service_package_id = fields.Many2one('product.product', string='Sub Package', domain="[('am_type', '=', 'service')]")

    package_discount = fields.Float('Package Discount (%)')
    service_ids = fields.Many2many('product.activity', 'product_allowed_service', 'product_tmpl_id', 'service_id',
                                   string='Allowed Services', ondelete='restrict', help='This field is used for packages only')

    sale_company_ids = fields.Many2many('res.company', relation="sale_product_company",
                                        column1="product_id", column2="company_id",
                                        string='Branches allowed to sell')
    use_company_ids = fields.Many2many('res.company', relation='use_product_company',
                                        column1='product_id', column2='company_id',
                                        string='Branches allowed for usage')
    branch_max_select = fields.Integer('Max Branches Selectable', help='Maximum number of branches that can be selected for usage', default=99)
    multi_branch_product_tmpl_id = fields.Many2one('product.template', 'Multi-Branch Service Package',
                                                   help='This is applicable only for single branch service.package. This points to the related multi-branch service package.')


    duration = fields.Integer('Validity', help='Validity in Months')
    duration_unit = fields.Selection([('day', 'Days'), ('week', 'Weeks'), ('month', 'Months')], string='Duration Unit', default='month')

    start_date = fields.Datetime('Start Date')  # Product active start date
    end_date = fields.Datetime('End Date')      # Product active end date

    class_period_type = fields.Selection([
        ('normal', 'Normal'),
        ('non_peak', 'Non Peak')
    ], string='Class Period Type', default='normal', help='Normal: Peak period class. Non Peak: Non-peak period class.')
    peak = fields.Boolean('Peak', default=True)  # Deprecated: Use class_period_type instead
    student_package = fields.Boolean('Student Package')
    legacy_categ_name = fields.Char('CategoryID')
    not_extendable = fields.Boolean('Not Extendable')
    conversion_base_price = fields.Float('Conversion Price', help='Base unit Price (per session) for Conversion of Package')

    # Specific for service package
    free_session = fields.Integer('Free Sessions')
    unlimited = fields.Boolean('Unlimited', help='Unlimited entries during the validity period')
    # single_club_price = fields.Float('Single Club Price', help='Price if used in a single club only - only for service package, Fitness')

    # Specific for credit package
    upgradable = fields.Boolean('No Restriction Upgrade')
    free_credit = fields.Float('Free Credit')

    # Specific for combined package
    package_ids = fields.One2many('combined.package.line', 'combined_id', string='Package Components')

    no_conversion_allowed = fields.Boolean('No Conversion Allowed')

    # Loyalty and Birthday Related
    no_earn_loyalty = fields.Boolean('No Earned Loyalty', help='Does not earn loyalty points')
    birthday_promo = fields.Boolean('Birthday Promo', help='Can be used in Birthday Promo (product only)', default=True)

    # Commission
    earn_commission = fields.Boolean('Earn Commission', default=True)

    @api.model
    def set_product_category(self):
        # Fetch categories
        wellness_service = self.env.ref('am_master.category_wellness_service')
        fitness_service = self.env.ref('am_master.category_fitness_service')
        pt_package = self.env.ref('am_master.category_pt_package')
        wellness_product = self.env.ref('am_master.category_wellness_product')
        fitness_product = self.env.ref('am_master.category_fitness_product')
        category_other = self.env.ref('am_master.category_other')

        # Service Types
        service_types = ['service', 'credit', 'booking', 'combined']

        # 1. Wellness Service
        domain_ws = [('am_type', 'in', service_types), ('detailed_type', '=', 'service'), ('division', '=', 'wellness')]
        products_ws = self.search(domain_ws)
        if products_ws:
            products_ws.write({'categ_id': wellness_service.id})

        # 2. Fitness Service
        domain_fs = [('am_type', 'in', service_types), ('detailed_type', '=', 'service'), ('division', '=', 'fitness')]
        products_fs = self.search(domain_fs)
        if products_fs:
            products_fs.write({'categ_id': fitness_service.id})

        # 3. PT Package
        domain_pt = [('am_type', 'in', service_types), ('detailed_type', '=', 'service'), ('division', '=', 'pt')]
        products_pt = self.search(domain_pt)
        if products_pt:
            products_pt.write({'categ_id': pt_package.id})

        # 4. Wellness Product
        domain_wp = [('detailed_type', 'in', ['consu', 'product']), ('division', '=', 'wellness')]
        products_wp = self.search(domain_wp)
        if products_wp:
            products_wp.write({'categ_id': wellness_product.id})

        # 5. Fitness Product
        domain_fp = [('detailed_type', 'in', ['consu', 'product']), ('division', '=', 'fitness')]
        products_fp = self.search(domain_fp)
        if products_fp:
            products_fp.write({'categ_id': fitness_product.id})

        # 6. Other (Everything else)
        processed_ids = (products_ws + products_fs + products_pt + products_wp + products_fp).ids
        domain_other = [('id', 'not in', processed_ids)]
        products_other = self.search(domain_other)
        if products_other:
            products_other.write({'categ_id': category_other.id})

class ProductProduct(models.Model):
    _inherit = 'product.product'

    def get_amore_categ(self):
        """
        the amore category is used in the am_sale_discount, when adding a category discount
        the categories are:
        - wellness service (wellness)
        - fitness service (fitness)
        - pt service (pt)
        - product
        """
        self.ensure_one()
        categ = self.detailed_type in ['product', 'consu'] and 'product' or self.division
        return categ


class CombinedPackageLine(models.Model):
    _name = 'combined.package.line'
    _description = 'Combined package line'

    combined_id = fields.Many2one('product.template', 'Combined Package', ondelete='cascade')
    package_id = fields.Many2one('product.template',
                                 'Package', domain=[('am_type', 'in', ['credit', 'service', 'session'])])
    qty = fields.Integer('Qty')


class ProductActivityType(models.Model):
    _name = 'product.activity.type'
    _description = 'Service Type (for booking)'

    name = fields.Char('Name')
    code = fields.Char('Code')
    is_mobile_bookable = fields.Boolean('Is Mobile Bookable', default=False)
    duration = fields.Float('Duration', help='Duration in hours', default=1)

class ProductActivity(models.Model):
    _name = 'product.activity'
    _description = 'Service'
    _rec_name = 'code'

    active = fields.Boolean('Active', default=True)
    name = fields.Char('Name', required=True)
    code = fields.Char('Code')
    service_type_id = fields.Many2one('product.activity.type', 'Service Type')
    session_product_id = fields.Many2one('product.template', 'Catalog product',
                                         help='This is the currently active catalog item for a session')
    package_product_ids = fields.Many2many('product.template', 'product_allowed_service', 'service_id', 'product_tmpl_id',
                                           string='Can be used in these product packages')
    service_commission_1 = fields.Float('Service Commission 1', help='Commission for therapist')
    service_commission_2 = fields.Float('Service Commission 2', help='Commission for therapist')
    service_commission_3 = fields.Float('Service Commission 3', help='Commission for therapist')
    default_price = fields.Float('Default Price', help='Used when doing a deduction from a credit package')
    value = fields.Float('Value', help='Value of the service, used for calculation of e.g. conversion from credit package to service package')
    birthday_discount_disallowed = fields.Boolean('Birthday Discount Disallowed', help='Do not apply birthday discount')
    credit_package_discount_disabled = fields.Boolean('Credit Package Discount Disabled', help='Do not apply discount from credit package when used')

    def get_default_price(self):
        """
        for a singleton, return the default price of the session_product
        """
        self.ensure_one()
        product_id = self.session_product_id
        if not product_id:
            return self.default_price
            # raise UserError('No session product defined for %s' % self.name)
        return product_id.list_price

    def create_session_product(self):
        for rec in self:
            vals = {
                'name': f'{rec.name} (Session)',
                'sale_ok': True,
                'detailed_type': 'service',
                'invoice_policy': 'order',
                'am_type': 'booking',
                'product_activity_id': rec.id,
                'list_price': rec.default_price
            }
            product_id = self.env['product.template'].create(vals)
            rec.session_product_id = product_id

    def show_all_product(self):
        self.ensure_one()
        domain = [('product_activity_id', '=', self.id), '|', ('active', '=', True), ('active', '=', False)]
        record_ids = self.env['product.template'].search(domain)
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Related Catalog Items',
            'view_mode': 'form',
            'res_model': 'product.template',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        if len(record_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = record_ids[0].id
        if len(record_ids) == 0:
            action = False

        return action

    def name_get(self):
        res = []
        for rec in self:
            res.append((rec.id, f'{rec.code} - {rec.name}'))
        return res

    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, name_get_uid=None):
        args = ['|', ('name', 'ilike', name), ('code', 'ilike', name)]
        activity_ids = self._search(args, limit=limit, access_rights_uid=name_get_uid)
        return activity_ids


class ProductBrand(models.Model):
    _name = 'product.brand'
    _description = 'Product Brand'

    active = fields.Boolean(string='Active', default=True)
    name = fields.Char('Name', required=True)