# -*- coding: utf-8 -*-

# Import odoo
from odoo import api, models


class TherapyOrderReprot(models.AbstractModel):
    _name = 'report.am_wellness.report_therapy_order_receipt'
    _description = 'Therapy Order Receipt'

    # Pass value to report
    @api.model
    def _get_report_values(self, docids, data=None):
        orders = self.env['wiz.therapy.form'].browse(docids)
        result = []

        for order in orders:
            credit_grouped = {}
            service_grouped = {}

            for line in order.line_ids.filtered(lambda r: r.product_activity_id):
                if line.type == 'credit' and line.credit_package_id:
                    pkg = line.credit_package_id
                    entry = credit_grouped.setdefault(pkg.id, {
                        'package': pkg,
                        'lines': [],
                        'deducted_amount': 0.0,
                    })
                    line_amount = abs(line.amount or 0.0)
                    entry['deducted_amount'] += line_amount
                    entry['lines'].append(line)

                elif line.type == 'service' and line.service_package_id:
                    pkg = line.service_package_id
                    entry = service_grouped.setdefault(pkg.id, {
                        'package': pkg,
                        'lines': [],
                        'deducted_qty': 0.0,
                    })
                    qty = line.qty or 0
                    entry['deducted_qty'] += qty
                    entry['lines'].append(line)

            credit_data = []
            for item in credit_grouped.values():
                package = item['package']
                end_balance = package.amount or 0.0
                open_balance = end_balance + item['deducted_amount']
                credit_data.append({
                    'package': package,
                    'open_balance': open_balance,
                    'end_balance': end_balance,
                    'lines': item['lines'],
                })

            service_data = []
            for item in service_grouped.values():
                package = item['package']
                end_balance = package.qty or 0.0
                open_balance = end_balance + item['deducted_qty']
                service_data.append({
                    'package': package,
                    'open_balance': open_balance,
                    'end_balance': end_balance,
                    'lines': item['lines'],
                })

            result.append({
                'order': order,
                'credit_grouped': credit_data,
                'service_grouped': service_data,
            })

        return {
            'doc_ids': docids,
            'doc_model': 'wiz.therapy.form',
            'docs': result,
        }

