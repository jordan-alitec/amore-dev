import io
import json
import ast
import xlsxwriter
from odoo import http
from odoo.http import request


def safe_parse_json(data_str):
    if not data_str:
        return {}
    try:
        return json.loads(data_str)
    except Exception:
        try:
            return ast.literal_eval(data_str)
        except Exception:
            return {}


class CommissionReportController(http.Controller):

    @http.route('/commission_report/download_xlsx', type='http', auth='user')
    def download_xlsx(self, id=None, **kwargs):
        report = request.env['commission.report'].browse(int(id))
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Commission Report')

        bold_format = workbook.add_format({'bold': True, 'border': 0, 'font_size': 14})
        label_format = workbook.add_format({'bold': True, 'border': 0})
        value_format = workbook.add_format({'border': 0})
        table_header_format = workbook.add_format({'bold': True, 'border': 1, 'bg_color': '#D3D3D3'})
        border_format = workbook.add_format({'border': 1})
        currency_format = workbook.add_format({'num_format': '#,##0.00', 'border': 1})
        job_title_format = workbook.add_format({'bold': True, 'border': 0})

        worksheet.set_column('A:Z', 25)
        worksheet.write('A1', 'Commission Report - %s' % report.name, bold_format)
        worksheet.write('A3', 'Date From:', label_format)
        worksheet.write('B3', report.date_from.strftime('%d/%m/%Y') if report.date_from else '', value_format)
        worksheet.write('A4', 'Date To:', label_format)
        worksheet.write('B4', report.date_to.strftime('%d/%m/%Y') if report.date_to else '', value_format)
        worksheet.write('A5', 'Company:', label_format)
        worksheet.write('B5', report.company_id.name or '', value_format)
        grouped_data = {}
        for line in report.commission_ids:
            job_title = line.job_id.name or 'No Job Title'
            grouped_data.setdefault(job_title, []).append(line)

        row = 7
        for job_title, lines in grouped_data.items():
            worksheet.write(row, 0, 'Job Title', label_format)
            worksheet.write(row, 1, job_title, job_title_format)
            row += 1

            json_keys = []
            first_line = lines[0]
            calc_data_first = safe_parse_json(first_line.calculation_detail)
            if isinstance(calc_data_first, dict):
                json_keys = list(calc_data_first.keys())

            worksheet.write(row, 0, 'Employee', table_header_format)
            worksheet.write(row, 1, 'Commission Amount', table_header_format)
            col = 2
            for key in json_keys:
                worksheet.write(row, col, key, table_header_format)
                col += 1
            row += 1

            for line in lines:
                worksheet.write(row, 0, line.employee_id.name or '', border_format)
                worksheet.write(row, 1, line.commission_amount or 0.0, currency_format)

                calc_data = safe_parse_json(line.calculation_detail)
                col = 2
                for key in json_keys:
                    worksheet.write(row, col, calc_data.get(key, ''), border_format)
                    col += 1
                row += 1

            row += 1

        workbook.close()
        output.seek(0)
        xlsx_data = output.read()

        filename = 'Commission_Report_%s.xlsx' % report.name.replace(' ', '_')
        return request.make_response(
            xlsx_data,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="%s"' % filename),
            ]
        )
