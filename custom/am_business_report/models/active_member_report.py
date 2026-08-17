from odoo import api, fields, models
from dateutil.relativedelta import relativedelta
import base64
import io
import logging

_logger = logging.getLogger(__name__)


class ActiveMemberReport(models.TransientModel):
    _name = 'active.member.report'
    _description = 'Active Member Report'

    line_ids = fields.One2many('active.member.report.line', 'report_id', string='Summary')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        lines = self._compute_lines()
        if 'line_ids' in fields_list:
            res['line_ids'] = lines
        return res

    def _get_active_fitness_packages(self):
        """Return all active fitness service packages with company info."""
        return self.env['service.package'].sudo().search([
            ('state', 'in', ['new', 'valid']),
            ('division', '=', 'fitness'),
        ])

    def _compute_lines(self):
        packages = self._get_active_fitness_packages()

        today = fields.Date.today()
        next_month_start = today.replace(day=1) + relativedelta(months=1)
        next_month_end = next_month_start + relativedelta(months=1) - relativedelta(days=1)

        # Group by company (branch)
        company_data = {}  # {company: {'active': set(partner_ids), 'expiring': set(partner_ids)}}

        for pkg in packages:
            company = pkg.sale_id.company_id if pkg.sale_id else self.env.company
            if not company:
                continue
            if company not in company_data:
                company_data[company] = {'active': set(), 'expiring': set()}
            company_data[company]['active'].add(pkg.partner_id.id)

            # Check if expiring next month — use stored fields for fast comparison
            effective_expiry = pkg.extended_date or pkg.expiry_date
            if effective_expiry and next_month_start <= effective_expiry <= next_month_end:
                company_data[company]['expiring'].add(pkg.partner_id.id)

        # For expiring: exclude members who have another active non-expiring package in the same branch
        # "non-expiring" = effective expiry > next_month_end (using stored fields)
        for company, data in company_data.items():
            confirmed_expiring = set()
            for partner_id in data['expiring']:
                other_active = packages.filtered(
                    lambda p, pid=partner_id, co=company: (
                        p.partner_id.id == pid
                        and (p.sale_id.company_id.id == co.id if p.sale_id else False)
                        and (p.extended_date or p.expiry_date) > next_month_end
                    )
                )
                if not other_active:
                    confirmed_expiring.add(partner_id)
            data['expiring'] = confirmed_expiring

        lines = []
        for company, data in sorted(company_data.items(), key=lambda x: x[0].name):
            lines.append((0, 0, {
                'company_id': company.id,
                'active_count': len(data['active']),
                'expiring_count': len(data['expiring']),
            }))
        return lines

    def action_refresh(self):
        self.line_ids.unlink()
        lines = self._compute_lines()
        self.write({'line_ids': lines})
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _build_excel(self, sheet_name, pkgs):
        import xlsxwriter
        today = fields.Date.today()
        HEADERS = ['Member Name', 'Membership ID', 'Mobile', 'Email',
                   'Package ID', 'Package Name', 'Status', 'Start Date',
                   'Expiry Date', 'Extended Date', 'Branch']
        col_widths = [30, 18, 18, 35, 12, 35, 12, 14, 14, 14, 25]

        def _pkg_row(pkg):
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
                branch,
            ]

        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {'in_memory': True})
        hdr_fmt = wb.add_format({
            'bold': True, 'bg_color': '#2F5496', 'font_color': '#FFFFFF',
            'border': 1, 'align': 'center', 'valign': 'vcenter',
        })
        cell_fmt = wb.add_format({'border': 1, 'valign': 'vcenter'})
        alt_fmt = wb.add_format({'border': 1, 'valign': 'vcenter', 'bg_color': '#EEF2FF'})

        ws = wb.add_worksheet(sheet_name)
        for col, (h, w) in enumerate(zip(HEADERS, col_widths)):
            ws.write(0, col, h, hdr_fmt)
            ws.set_column(col, col, w)
        for row, pkg in enumerate(pkgs, 1):
            fmt = alt_fmt if row % 2 == 0 else cell_fmt
            for col, val in enumerate(_pkg_row(pkg)):
                ws.write(row, col, val, fmt)

        wb.close()
        buf.seek(0)
        return base64.b64encode(buf.read()), today

    def _download(self, file_content, filename):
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

    def action_export_active(self):
        packages = self._get_active_fitness_packages()
        file_content, today = self._build_excel('Active Members', packages)
        return self._download(file_content, f'active_members_{today}.xlsx')

    def action_export_renewal(self):
        packages = self._get_active_fitness_packages()
        today = fields.Date.today()
        next_month_start = today.replace(day=1) + relativedelta(months=1)
        next_month_end = next_month_start + relativedelta(months=1) - relativedelta(days=1)
        expiring_pkg_ids = set()
        for pkg in packages:
            effective_expiry = pkg.extended_date or pkg.expiry_date
            if effective_expiry and next_month_start <= effective_expiry <= next_month_end:
                company = pkg.sale_id.company_id if pkg.sale_id else None
                if company:
                    other = packages.filtered(
                        lambda p, pid=pkg.partner_id.id, co=company.id: (
                            p.id != pkg.id
                            and p.partner_id.id == pid
                            and (p.sale_id.company_id.id == co if p.sale_id else False)
                            and (p.extended_date or p.expiry_date) > next_month_end
                        )
                    )
                    if not other:
                        expiring_pkg_ids.add(pkg.id)
        expiring_pkgs = packages.filtered(lambda p: p.id in expiring_pkg_ids)
        file_content, today = self._build_excel('Expiring Next Month', expiring_pkgs)
        return self._download(file_content, f'renewal_report_{today}.xlsx')


class ActiveMemberReportLine(models.TransientModel):
    _name = 'active.member.report.line'
    _description = 'Active Member Report Line'
    _order = 'company_id'

    report_id = fields.Many2one('active.member.report', ondelete='cascade')
    company_id = fields.Many2one('res.company', string='Branch', readonly=True)
    active_count = fields.Integer(string='Active Members', readonly=True)
    expiring_count = fields.Integer(string='Expiring Next Month', readonly=True)
