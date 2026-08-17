# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ReportStockList(models.AbstractModel):
    _name = 'report.am_stock.report_stock_list'
    _description = 'Stock List Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        return {
            'doc_ids': docids,
            'doc_model': 'product.template',
            'docs': self.env['product.template'].browse(docids),
            'company': self.env.company,
            'print_date': fields.Date.context_today(self).strftime('%d/%m/%Y'),
        }
