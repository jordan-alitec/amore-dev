from odoo import api, fields, models, tools
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class BranchReport(models.Model):
    _name = "branch.report"
    _description = "Branch Sales Analysis Report"
    _auto = False
    _rec_name = 'date'
    _order = 'date desc'

    @api.model
    def _get_done_states(self):
        return ['sale', 'done']

    name = fields.Char('Order Reference', readonly=True)
    date = fields.Datetime('Order Date', readonly=True)
    product_id = fields.Many2one('product.product', 'Product Variant', readonly=True)
    product_uom = fields.Many2one('uom.uom', 'Unit of Measure', readonly=True)
    product_uom_qty = fields.Float('Qty Ordered', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Customer', readonly=True)
    company_id = fields.Many2one('res.company', 'Company', readonly=True)
    user_id = fields.Many2one('res.users', 'Salesperson', readonly=True)
    price_total = fields.Float('Total', readonly=True)
    price_subtotal = fields.Float('Untaxed Total', readonly=True)
    tendered_amount = fields.Float('Tendered Amount', readonly=True,)
    product_tmpl_id = fields.Many2one('product.template', 'Product', readonly=True)
    categ_id = fields.Many2one('product.category', 'Product Category', readonly=True)
    nbr = fields.Integer('# of Lines', readonly=True)
    division = fields.Selection([('wellness', 'Wellness'),
                                 ('fitness', 'Fitness'),
                                 ('pt', 'Personal Trainer')], string='Division',
                                help='used for discount calculation, and fitness class booking', readonly=True)
    detailed_type = fields.Selection([
        ('product', 'Storable Product'),
        ('consu', 'Consumable'),
        ('service', 'Service')], string='Product Type', default='consu', readonly=True)

    state = fields.Selection([
        ('draft', 'Draft Quotation'),
        ('sent', 'Quotation Sent'),
        ('sale', 'Sales Order'),
        ('done', 'Sales Done'),
        ('cancel', 'Cancelled'),
    ], string='Status', readonly=True)

    discount = fields.Float('Discount %', readonly=True)
    discount_amount = fields.Float('Discount Amount', readonly=True)

    order_id = fields.Many2one('sale.order', 'Order #', readonly=True)

    def _with_sale(self):
        return ""

    def _select_sale(self):
        select_ = f"""
                MIN(l.id) AS id,
                l.product_id AS product_id,
                t.uom_id AS product_uom,
                CASE WHEN l.product_id IS NOT NULL THEN SUM(l.product_uom_qty / u.factor * u2.factor) ELSE 0 END AS product_uom_qty,
                CASE WHEN l.product_id IS NOT NULL THEN SUM(l.price_total
                    / {self._case_value_or_one('s.currency_rate')}
                    * {self._case_value_or_one('currency_table.rate')}
                    ) ELSE 0
                END AS price_total,
                CASE WHEN l.product_id IS NOT NULL THEN SUM(l.price_subtotal
                    / {self._case_value_or_one('s.currency_rate')}
                    * {self._case_value_or_one('currency_table.rate')}
                    ) ELSE 0
                END AS price_subtotal,
                CASE WHEN l.product_id IS NOT NULL THEN SUM(l.tendered_amount
                    ) ELSE 0
                END AS tendered_amount,
                COUNT(*) AS nbr,
                s.name AS name,
                s.date_order AS date,
                s.state AS state,
                s.partner_id AS partner_id,
                s.user_id AS user_id,
                s.company_id AS company_id,
                t.categ_id AS categ_id,
                t.division AS division,
                t.detailed_type AS detailed_type,
                p.product_tmpl_id,
                l.discount AS discount,
                CASE WHEN l.product_id IS NOT NULL THEN SUM(l.price_unit * l.product_uom_qty * l.discount / 100.0
                    / {self._case_value_or_one('s.currency_rate')}
                    * {self._case_value_or_one('currency_table.rate')}
                    ) ELSE 0
                END AS discount_amount,
                s.id AS order_id"""

        additional_fields_info = self._select_additional_fields()
        template = """,
                %s AS %s"""
        for fname, query_info in additional_fields_info.items():
            select_ += template % (query_info, fname)

        return select_

    def _case_value_or_one(self, value):
        return f"""CASE COALESCE({value}, 0) WHEN 0 THEN 1.0 ELSE {value} END"""

    def _select_additional_fields(self):
        """Hook to return additional fields SQL specification for select part of the table query.

        :returns: mapping field -> SQL computation of field, will be converted to '_ AS _field' in the final table definition
        :rtype: dict
        """
        return {}

    def _from_sale(self):
        return """
                sale_order_line l
                LEFT JOIN sale_order s ON s.id=l.order_id
                JOIN res_partner partner ON s.partner_id = partner.id
                LEFT JOIN product_product p ON l.product_id=p.id
                LEFT JOIN product_template t ON p.product_tmpl_id=t.id
                LEFT JOIN uom_uom u ON u.id=l.product_uom
                LEFT JOIN uom_uom u2 ON u2.id=t.uom_id
                JOIN {currency_table} ON currency_table.company_id = s.company_id
                """.format(
            currency_table=self.env['res.currency']._get_query_currency_table(
                {
                    'multi_company': True,
                    'date': {'date_to': fields.Date.today()}
                }),
        )

    def _where_sale(self):
        return """
                l.display_type IS NULL"""

    def _group_by_sale(self):
        return """
                l.product_id,
                l.order_id,
                t.uom_id,
                t.categ_id,
                t.division,
                t.detailed_type,
                s.name,
                s.date_order,
                s.partner_id,
                s.user_id,
                s.state,
                s.company_id,
                p.product_tmpl_id,
                l.discount,
                s.id,
                currency_table.rate"""

    def _query(self):
        with_ = self._with_sale()
        return f"""
                {"WITH" + with_ + "(" if with_ else ""}
                SELECT {self._select_sale()}
                FROM {self._from_sale()}
                WHERE {self._where_sale()}
                GROUP BY {self._group_by_sale()}
                {")" if with_ else ""}
            """

    @property
    def _table_query(self):
        return self._query()


