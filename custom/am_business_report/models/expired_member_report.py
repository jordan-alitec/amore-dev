from odoo import api, fields, models
from dateutil.relativedelta import relativedelta
import base64
import io
import logging

_logger = logging.getLogger(__name__)


class ExpiredMemberReport(models.TransientModel):
    _name = 'expired.member.report'
    _description = 'Expired Member Report'

    line_ids = fields.One2many('expired.member.report.line', 'report_id', string='Results')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'line_ids' in fields_list:
            res['line_ids'] = self._compute_lines()
        return res

    def _date_range(self, months_ago):
        """Return (start, end) of the calendar month N months ago."""
        today = fields.Date.today()
        first = (today.replace(day=1) - relativedelta(months=months_ago))
        last = first + relativedelta(months=1) - relativedelta(days=1)
        return first, last

    def _get_active_partner_ids(self):
        """Partners who currently have an active fitness package."""
        active = self.env['service.package'].sudo().search([
            ('state', 'in', ['new', 'valid']),
            ('division', '=', 'fitness'),
        ])
        return set(active.mapped('partner_id.id'))

    def _get_expired_packages(self, months_ago):
        """
        Fitness packages whose effective expiry date falls within the calendar
        month N months ago, excluding members who have an active package today.

        Filters by date directly in SQL (both fields are stored) for performance:
        - If extended_date is set, use it (always >= expiry_date)
        - Otherwise fall back to expiry_date
        """
        start, end = self._date_range(months_ago)
        active_partner_ids = self._get_active_partner_ids()

        domain = [
            ('division', '=', 'fitness'),
            ('state', 'in', ['expired', 'done']),
            '|',
            '&', ('extended_date', '!=', False),
                 ('extended_date', '>=', start), ('extended_date', '<=', end),
            '&', ('extended_date', '=', False),
                 ('expiry_date', '>=', start), ('expiry_date', '<=', end),
        ]
        candidates = self.env['service.package'].sudo().search(domain)
        return candidates.filtered(lambda p: p.partner_id.id not in active_partner_ids)

    def _compute_lines(self):
        periods = {1: {}, 2: {}, 3: {}}  # {months_ago: {company: set(partner_ids)}}

        for m in (1, 2, 3):
            for pkg in self._get_expired_packages(m):
                company = pkg.sale_id.company_id if pkg.sale_id else None
                if not company:
                    continue
                periods[m].setdefault(company, set()).add(pkg.partner_id.id)

        # Collect all companies
        all_companies = set()
        for m in (1, 2, 3):
            all_companies |= set(periods[m].keys())

        lines = []
        for company in sorted(all_companies, key=lambda c: c.name):
            lines.append((0, 0, {
                'company_id': company.id,
                'expired_1m_count': len(periods[1].get(company, set())),
                'expired_2m_count': len(periods[2].get(company, set())),
                'expired_3m_count': len(periods[3].get(company, set())),
            }))
        return lines

    def action_refresh(self):
        self.line_ids.unlink()
        self.write({'line_ids': self._compute_lines()})
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_export_excel(self):
        import xlsxwriter
        today = fields.Date.today()

        HEADERS = ['Member Name', 'Membership ID', 'Mobile', 'Email',
                   'Package ID', 'Package Name', 'Status', 'Start Date',
                   'Expiry Date', 'Extended Date', 'Branch', 'Expired (months ago)']
        col_widths = [30, 18, 18, 35, 12, 35, 12, 14, 14, 14, 25, 20]

        def _pkg_row(pkg, months_ago):
            branch = pkg.sale_id.company_id.name if pkg.sale_id and pkg.sale_id.company_id else ''
            return [
                pkg.partner_id.name or '',
                pkg.partner_id.membership or '',
                pkg.partner_id.mobile or '',
                pkg.partner_id.email or '',
                pkg.id,
                pkg.product_id.name or '',
                pkg.state or '',
                str(pkg.start_date) if pkg.start_date else '',
                str(pkg.expiry_date) if pkg.expiry_date else '',
                str(pkg.extended_date) if pkg.extended_date else '',
                # effective expiry = compute_expiry_date() = max(expiry_date, extended_date)
                branch,
                months_ago,
            ]

        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {'in_memory': True})
        hdr_fmt = wb.add_format({
            'bold': True, 'bg_color': '#2F5496', 'font_color': '#FFFFFF',
            'border': 1, 'align': 'center', 'valign': 'vcenter',
        })
        cell_fmt = wb.add_format({'border': 1, 'valign': 'vcenter'})
        alt_fmt = wb.add_format({'border': 1, 'valign': 'vcenter', 'bg_color': '#FFF3E0'})

        ws = wb.add_worksheet('Expired Members')
        for col, (h, w) in enumerate(zip(HEADERS, col_widths)):
            ws.write(0, col, h, hdr_fmt)
            ws.set_column(col, col, w)

        row = 1
        for m in (1, 2, 3):
            for pkg in self._get_expired_packages(m):
                fmt = alt_fmt if row % 2 == 0 else cell_fmt
                for col, val in enumerate(_pkg_row(pkg, m)):
                    ws.write(row, col, val, fmt)
                row += 1

        wb.close()
        buf.seek(0)
        file_content = base64.b64encode(buf.read())

        filename = f'expired_members_{today}.xlsx'
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': file_content,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }


class ExpiredMemberReportLine(models.TransientModel):
    _name = 'expired.member.report.line'
    _description = 'Expired Member Report Line'
    _order = 'company_id'

    report_id = fields.Many2one('expired.member.report', ondelete='cascade')
    company_id = fields.Many2one('res.company', string='Branch', readonly=True)
    expired_1m_count = fields.Integer(string='Expired 1 Month Ago', readonly=True)
    expired_2m_count = fields.Integer(string='Expired 2 Months Ago', readonly=True)
    expired_3m_count = fields.Integer(string='Expired 3 Months Ago', readonly=True)
