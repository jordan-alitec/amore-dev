# -*- coding: utf-8 -*-

from odoo import api, fields, models
import logging

_logger = logging.getLogger(__name__)


class DailySalesReport(models.Model):
    _name = "daily.sales.report"
    _description = "Daily Sales Report by Division"
    _auto = False
    _rec_name = 'date'
    _order = 'date desc'

    # Dimension fields
    date = fields.Date('Date', readonly=True)
    company_id = fields.Many2one('res.company', 'Branch', readonly=True)
    division = fields.Selection([
        ('wellness', 'Wellness'),
        ('fitness', 'Fitness'),
        ('pt', 'Personal Trainer')
    ], string='Division', readonly=True)
    product_category_id = fields.Many2one('product.category', string='Product Category', readonly=True)
    product_type = fields.Selection([
        ('consu', 'Consumable'),
        ('service', 'Service'),
        ('product', 'Storable Product')
    ], string='Product Type', readonly=True)

    # Measure fields
    tendered_amount = fields.Float('Total Sales', readonly=True)
    order_count = fields.Integer('Number of Orders', readonly=True)
    line_count = fields.Integer('Number of Lines', readonly=True)

    @property
    def _table_query(self):
        return """
            SELECT
                ROW_NUMBER() OVER (ORDER BY DATE(s.date_order), s.company_id, t.division, t.categ_id, t.detailed_type) AS id,
                DATE(s.date_order) AS date,
                s.company_id AS company_id,
                t.division AS division,
                t.categ_id AS product_category_id,
                t.detailed_type AS product_type,
                SUM(l.tendered_amount) AS tendered_amount,
                COUNT(DISTINCT s.id) AS order_count,
                COUNT(l.id) AS line_count
            FROM
                sale_order_line l
                INNER JOIN sale_order s ON s.id = l.order_id
                LEFT JOIN product_product p ON l.product_id = p.id
                LEFT JOIN product_template t ON p.product_tmpl_id = t.id
            WHERE
                l.display_type IS NULL
                AND s.state IN ('sale', 'done')
                AND t.division IS NOT NULL
            GROUP BY
                DATE(s.date_order),
                s.company_id,
                t.division,
                t.categ_id,
                t.detailed_type
        """
