# -*- coding: utf-8 -*-

from odoo import fields, models, tools


class DailyClosingData(models.Model):
    _name = 'am.daily.closing.data'
    _description = 'Daily Closing Raw Data'
    _auto = False
    _order = 'date desc, journal_id'

    date = fields.Date(string='Date', readonly=True)
    company_id = fields.Many2one('res.company', string='Branch', readonly=True)
    journal_id = fields.Many2one('account.journal', string='Journal', readonly=True)
    terminal_id = fields.Many2one('am.pos.terminal', string='POS Terminal', readonly=True)
    account_id = fields.Many2one('account.account', string='Account', readonly=True)
    move_name = fields.Char(string='Payment #', readonly=True)
    name = fields.Char(string='Label', readonly=True)
    amount = fields.Monetary(string='Amount', currency_field='currency_id', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    aml.id AS id,
                    aml.date AS date,
                    aml.company_id AS company_id,
                    aml.journal_id AS journal_id,
                    COALESCE(am.terminal_id, ap.terminal_id) AS terminal_id,
                    aml.account_id AS account_id,
                    am.name AS move_name,
                    aml.name AS name,
                    aml.balance AS amount,
                    aml.currency_id AS currency_id
                FROM
                    account_move_line aml
                JOIN
                    account_journal aj ON aml.journal_id = aj.id
                JOIN
                    account_move am ON aml.move_id = am.id
                LEFT JOIN
                    account_payment ap ON ap.move_id = am.id
                WHERE
                    aj.type IN ('cash', 'bank')
                    AND aml.account_id = aj.default_account_id
                    AND aml.date >= CURRENT_DATE - INTERVAL '2 years'
                    AND aml.parent_state = 'posted'
            )
        """ % self._table)
