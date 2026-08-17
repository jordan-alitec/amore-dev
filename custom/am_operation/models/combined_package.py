# -*- coding: utf-8 -*-

from odoo import fields, models, tools


class CombinedPackageView(models.Model):
    _name = 'combined.package.view'
    _auto = False
    _description = 'Combined Package View'

    type = fields.Selection([('credit', 'Credit'), ('service', 'Service')], string="Type")
    date = fields.Datetime(string="Date")
    partner_id = fields.Many2one('res.partner',string="Owner")
    receipt = fields.Char(string="Receipt")
    shared = fields.Boolean(string="Shared")
    is_combo = fields.Boolean(string="Combo")
    original = fields.Float(string="Original")
    remaining = fields.Float(string="Remaining")
    expiry = fields.Date(string="Expire Date")
    division = fields.Char(string="Division")
    product_id = fields.Many2one('product.product', string="Product")
    # product_name = fields.Char(string="Product Name")
    product_code = fields.Char(string="Product Code")
    state = fields.Selection([
        ('new', 'New'),
        ('valid', 'Valid'),
        ('expired', 'Expired'),
        ('done', 'Done'),
        ('converted', 'Converted'),
        ('extended', 'Extended'),
        ('cancelled', 'Cancelled')], string='Status')
    package_id = fields.Integer(string="Package ID")  # original ID of service/credit package

    def _credit_package_columns(self):
        return """
            cp.id AS id,
            'credit' AS type,
            cp.create_date AS date,
            cp.partner_id,
            cp.origin AS receipt,
            EXISTS (
                SELECT 1 FROM credit_package_allowed_partner rel
                WHERE rel.package_id = cp.id
            ) AS shared,
            (cp.combo_package_id IS NOT NULL) AS is_combo,
            (cp.original_amount + cp.original_free_credit) AS original,
            (cp.amount + cp.free_credit) AS remaining,
            cp.extended_date AS expiry,
            NULL AS division,
            pp.id AS product_id,
            pt.default_code AS product_code,
            cp.state AS state,
            cp.id AS package_id
        """

    def _service_package_columns(self):
        return """
            sp.id + 1000000 AS id,
            'service' AS type,
            sp.create_date AS date,
            sp.partner_id,
            sp.origin AS receipt,
            EXISTS (
                SELECT 1 FROM service_package_allowed_partner rel
                WHERE rel.package_id = sp.id
            ) AS shared,
            (sp.combo_package_id IS NOT NULL) AS is_combo,
            sp.purchased_qty AS original,
            sp.qty AS remaining,
            sp.expiry_date AS expiry,
            sp.division AS division,
            pp.id AS product_id,
            pt.default_code AS product_code,
            sp.state AS state,
            sp.id AS package_id
        """

    def init(self):
        tools.drop_view_if_exists(self._cr, self._table)
        self._cr.execute(f"""
            CREATE OR REPLACE VIEW combined_package_view AS (
                SELECT {self._credit_package_columns()}
                FROM credit_package cp
                LEFT JOIN product_product pp ON cp.product_id = pp.id
                LEFT JOIN product_template pt ON pp.product_tmpl_id = pt.id

                UNION

                SELECT {self._service_package_columns()}
                FROM service_package sp
                LEFT JOIN product_product pp ON sp.product_id = pp.id
                LEFT JOIN product_template pt ON pp.product_tmpl_id = pt.id
            );
        """)

    def open_related_package(self):
        if self.type == 'credit':
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'credit.package',
                'res_id': self.package_id,
                'view_mode': 'form',
            }
        elif self.type == 'service':
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'service.package',
                'res_id': self.package_id,
                'view_mode': 'form',
            }

