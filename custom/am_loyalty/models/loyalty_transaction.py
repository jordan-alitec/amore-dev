from odoo import api, fields, models, tools


class AmoreLoyaltyTransaction(models.Model):
    _name = 'amore.loyalty.transaction'
    _description = 'Loyalty Transaction'
    _auto = False
    _order = 'date, id'

    partner_id = fields.Many2one('res.partner', string='Customer', readonly=True)
    date = fields.Date(string='Date', readonly=True)
    type = fields.Selection([
        ('earn', 'Earn'),
        ('redeem', 'Redeem'),
    ], string='Type', readonly=True)
    loyalty_id = fields.Many2one('amore.loyalty', string='Loyalty Record', readonly=True)
    sale_line_id = fields.Many2one('sale.order.line', string='Sale Line', readonly=True)
    sale_order_id = fields.Many2one('sale.order', string='Sale Order', related='sale_line_id.order_id')
    payment_id = fields.Many2one('account.payment', string='Payment', readonly=True)
    points = fields.Integer(string='Points', readonly=True)  # + for earn, - for redeem
    balance = fields.Integer(string='Balance', readonly=True)
    note = fields.Text(string='Note', readonly=True)
    reference = fields.Char(string='Reference', readonly=True)
    loyalty_state = fields.Selection(
        related='loyalty_id.state',
        string='Status',
        readonly=True,
    )

    def open_order(self):
        self.ensure_one()
        if self.type == 'redeem' and self.sale_order_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Sale Order',
                'res_model': 'sale.order',
                'view_mode': 'form',
                'res_id': self.sale_order_id.id,
            }
        return self.loyalty_id.show_order()

    def get_formview_action(self, access_uid=None):
        result = self.open_order()
        if result:
            return result
        return super().get_formview_action(access_uid=access_uid)

    def init(self):
        tools.drop_view_if_exists(self._cr, self._table)
        self._cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                -- Earn transactions: creation of loyalty buckets
                SELECT
                    l.id AS id,
                    l.partner_id AS partner_id,
                    l.date AS date,
                    'earn'::varchar AS type,
                    l.id AS loyalty_id,
                    NULL::integer AS sale_line_id,
                    l.payment_id AS payment_id,
                    l.point AS points,
                    CASE WHEN l.state IN ('cancelled', 'expired') THEN 0 ELSE l.balance END AS balance,
                    l.note AS note,
                    -- Reference: invoice_origin from the reconciled invoice (e.g. "S00042"),
                    -- falling back to the payment reference number if no invoice is found.
                    -- Assumption: each payment is for a single invoice. LIMIT 1 guards against
                    -- edge cases where this does not hold, but no guarantee is made on which
                    -- invoice_origin is returned in that scenario.
                    CASE
                        WHEN l.payment_id IS NOT NULL THEN COALESCE(
                            -- Priority 1: invoice_origin from the reconciled invoice
                            (
                                SELECT inv.invoice_origin
                                FROM account_payment ap
                                JOIN account_move pay_move ON ap.move_id = pay_move.id
                                JOIN account_move_line pay_line ON pay_move.id = pay_line.move_id
                                JOIN account_partial_reconcile apr
                                    ON pay_line.id = apr.debit_move_id OR pay_line.id = apr.credit_move_id
                                JOIN account_move_line inv_line
                                    ON (CASE WHEN pay_line.id = apr.debit_move_id
                                             THEN apr.credit_move_id
                                             ELSE apr.debit_move_id END) = inv_line.id
                                JOIN account_move inv
                                    ON inv_line.move_id = inv.id
                                   AND inv.move_type IN ('out_invoice', 'out_refund')
                                   AND inv.invoice_origin IS NOT NULL
                                WHERE ap.id = l.payment_id
                                LIMIT 1
                            ),
                            -- Priority 2: fallback to payment reference number
                            (
                                SELECT am.name
                                FROM account_payment ap
                                JOIN account_move am ON ap.move_id = am.id
                                WHERE ap.id = l.payment_id
                            )
                        )
                        ELSE NULL
                    END AS reference
                FROM amore_loyalty l

                UNION ALL

                -- Redeem transactions: usage of loyalty via sale.line.loyalty
                SELECT
                    1000000000 + sl.id AS id,
                    l.partner_id AS partner_id,
                    COALESCE(so.date_order::date, sl.create_date::date) AS date,
                    'redeem'::varchar AS type,
                    sl.loyalty_id AS loyalty_id,
                    sl.sale_line_id AS sale_line_id,
                    NULL::integer AS payment_id,
                    -sl.point_used AS points,
                    0 AS balance,
                    NULL::text AS note,
                    so.name AS reference
                FROM sale_line_loyalty sl
                JOIN amore_loyalty l ON sl.loyalty_id = l.id
                LEFT JOIN sale_order_line sol ON sl.sale_line_id = sol.id
                LEFT JOIN sale_order so ON sol.order_id = so.id
            )
        """ % self._table)

