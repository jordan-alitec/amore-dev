from odoo import fields, models, tools


class AmoreLoyaltyExpiryReport(models.Model):
    _name = 'amore.loyalty.expiry.report'
    _description = 'Loyalty Expiry Report'
    _auto = False
    _order = 'partner_id, expiry_year, id'

    partner_id = fields.Many2one('res.partner', string='Customer', readonly=True)
    expiry_year = fields.Integer(string='Expiry Year', readonly=True)
    expired_points = fields.Integer(string='Expired Points', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self._cr, self._table)
        self._cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                WITH usage_before_expiry AS (
                    SELECT
                        l.id AS loyalty_id,
                        COALESCE(SUM(sl.point_used), 0) AS used_before_expiry
                    FROM amore_loyalty l
                    LEFT JOIN sale_line_loyalty sl ON sl.loyalty_id = l.id
                    LEFT JOIN sale_order_line sol ON sl.sale_line_id = sol.id
                    LEFT JOIN sale_order so ON sol.order_id = so.id
                    -- use same date logic as redemption transactions
                    WHERE COALESCE(so.date_order::date, sl.create_date::date) < l.expiry_date
                    GROUP BY l.id
                )
                SELECT
                    ROW_NUMBER() OVER () AS id,
                    l.partner_id AS partner_id,
                    EXTRACT(YEAR FROM l.expiry_date)::int AS expiry_year,
                    SUM(GREATEST(l.point - COALESCE(u.used_before_expiry, 0), 0))::int AS expired_points
                FROM amore_loyalty l
                LEFT JOIN usage_before_expiry u ON u.loyalty_id = l.id
                WHERE l.expiry_date IS NOT NULL
                  AND EXTRACT(YEAR FROM l.expiry_date) < EXTRACT(YEAR FROM CURRENT_DATE)
                GROUP BY l.partner_id, EXTRACT(YEAR FROM l.expiry_date)
            )
        """ % self._table)

