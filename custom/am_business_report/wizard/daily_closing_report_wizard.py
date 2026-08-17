# -*- coding: utf-8 -*-

from odoo import api, fields, models
from datetime import timedelta


class DailyClosingReportWizard(models.TransientModel):
    _name = "am.daily.closing.report.wizard"
    _description = "Daily Closing Report Wizard"

    def _default_date_start(self):
        return fields.Date.today() - timedelta(days=30)

    def _default_date_end(self):
        return fields.Date.today()

    company_id = fields.Many2one('res.company', string='Branch', required=True, default=lambda self: self.env.company)
    date_start = fields.Date(string='Start Date', required=True, default=_default_date_start)
    date_end = fields.Date(string='End Date', required=True, default=_default_date_end)

    def action_print_report(self):
        self.ensure_one()
        return self.env.ref('am_business_report.action_report_daily_closing').report_action(self)
