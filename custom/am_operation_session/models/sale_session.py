from odoo import models, fields, api
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class SaleSession(models.Model):
    _name = 'amore.sale.session'
    _description = 'Sale Session'
    _order = 'session_date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    session_date = fields.Date(string='Session Date')
    open_datetime = fields.Datetime(string='Open Datetime')
    close_datetime = fields.Datetime(string='Close Datetime')
    open_by = fields.Many2one('res.users', string='Opened By')
    closed_by = fields.Many2one('res.users', string='Closed By', tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    closed = fields.Boolean(string='Closed', compute='_compute_closed', store=True, tracking=True)
    note = fields.Text(string='Note', tracking=True)
    journal_summary_ids = fields.One2many('amore.sale.session.journal_summary', 'amore_session_id', string='Journal Summary')
    journal_terminal_summary_ids = fields.One2many(
        'amore.sale.session.journal_terminal_summary',
        'amore_session_id',
        string='Journal Terminal Summary',
    )

    @api.depends('close_datetime')
    def _compute_closed(self):
        for session in self:
            session.closed = bool(session.close_datetime)

    def button_close(self):
        for session in self:
            session.compute_payment_summary()
            session.write({
                'close_datetime': fields.Datetime.now(),
                'closed_by': self.env.user.id
            })
                

    def button_reopen(self):
        from datetime import timedelta
        SGT_OFFSET = timedelta(hours=8)
        today_sgt = (fields.Datetime.now() + SGT_OFFSET).date()

        is_branch_manager = self.env.user.has_group('am_master.group_branch_manager')

        for session in self:
            if session.session_date == today_sgt:
                # Any internal user can reopen today's session
                pass
            else:
                # Past (or future) session — branch manager only
                if not is_branch_manager:
                    raise UserError(
                        "You do not have the rights to reopen a past session. "
                        "Please contact your Branch Manager."
                    )

            session.write({
                'close_datetime': False,
                'closed_by': False,
            })
            session.journal_summary_ids.sudo().unlink()
            session.journal_terminal_summary_ids.sudo().unlink()

    @api.model
    def auto_close_previous_sessions(self):
        """
        Close all unclosed sessions dated before today (Singapore time, UTC+8).
        Intended to be called by a scheduled action at 00:01 SGT daily.
        """
        from datetime import timedelta
        offset = timedelta(hours=8)
        today_local = (fields.Datetime.now() + offset).date()

        all_companies = self.env['res.company'].sudo().search([])
        for company in all_companies:
            unclosed_sessions = self.sudo().search([
                ('company_id', '=', company.id),
                ('closed', '=', False),
                ('session_date', '<', today_local),
            ])

            if not unclosed_sessions:
                _logger.info(f'auto_close_previous_sessions: no unclosed previous sessions found for {company.name}.')
                continue

            for session in unclosed_sessions:
                try:
                    _logger.info(f'auto_close_previous_sessions: closing session {session.id} for date {session.session_date} (company {session.company_id.name})')
                    session.button_close()
                except Exception as e:
                    _logger.error(f'auto_close_previous_sessions: failed to close session {session.id} for date {session.session_date}: {e}', exc_info=True)

    def compute_payment_summary(self):
        self.ensure_one()
        if self.closed:
            raise UserError('Payment Summary is already closed')

        self.journal_summary_ids.sudo().unlink()
        self.journal_terminal_summary_ids.sudo().unlink()

        journals = self.env['account.journal'].search([
            ('company_id', '=', self.company_id.id),
            ('type', 'in', ['cash', 'bank']),
        ])

        journal_totals = {journal.id: 0.0 for journal in journals}
        journal_terminal_totals = {}
        has_terminal_field = 'terminal_id' in self.env['account.payment']._fields

        payments = self.env['account.payment'].search([
            ('company_id', '=', self.company_id.id),
            ('date', '=', self.session_date),
        ])

        for payment in payments.filtered(lambda r: r.state == 'posted'):
            journal_id = payment.journal_id.id
            if journal_id not in journal_totals:
                journal_totals[journal_id] = 0.0
            journal_totals[journal_id] += payment.amount

            terminal = payment.terminal_id if has_terminal_field else False
            terminal_ref_id = terminal.id if terminal else False
            terminal_name = terminal.name if terminal else 'No POS Terminal'
            key = (journal_id, terminal_ref_id, terminal_name)
            if key not in journal_terminal_totals:
                journal_terminal_totals[key] = 0.0
            journal_terminal_totals[key] += payment.amount

        for journal_id, amount in journal_totals.items():
            self.env['amore.sale.session.journal_summary'].create({
                'amore_session_id': self.id,
                'journal_id': journal_id,
                'amount': amount,
            })

        for (journal_id, terminal_ref_id, terminal_name), amount in journal_terminal_totals.items():
            self.env['amore.sale.session.journal_terminal_summary'].create({
                'amore_session_id': self.id,
                'journal_id': journal_id,
                'terminal_ref_id': terminal_ref_id,
                'terminal_name': terminal_name,
                'amount': amount,
            })

    def show_payment(self):
        self.ensure_one()
        payments = self.env['account.payment'].search([
            ('company_id', '=', self.company_id.id),
            ('date', '=', self.session_date),
        ])
        return {
            'type': 'ir.actions.act_window',
            'name': f'Payments - {self.session_date}',
            'res_model': 'account.payment',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', payments.ids)],
            'target': 'current',
        }

    def button_free_item(self):
        self.ensure_one()
        from datetime import datetime as dt
        start = dt.combine(self.session_date, dt.min.time())
        end = dt.combine(self.session_date, dt.max.time())
        count = self.env['sale.order.line'].search_count([
            ('company_id', '=', self.company_id.id),
            ('order_id.date_order', '>=', start),
            ('order_id.date_order', '<=', end),
            ('price_unit', '=', 0),
            ('display_type', '=', False),
            ('am_line_type', 'in', ['order_discount', 'item_discount', 'category_discount']),
        ])
        if not count:
            return {
                'type': 'ir.actions.act_window.message',
                'title': 'Notification',
                'message': 'No Freebies given out',
                'close_button_title': 'Close',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Daily Free Item',
            'res_model': 'wiz.daily.free.item',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_report_date': self.session_date,
                'default_company_id': self.company_id.id,
            }
        }

    def button_discount_voucher(self):
        self.ensure_one()
        from datetime import datetime as dt
        start = dt.combine(self.session_date, dt.min.time())
        end = dt.combine(self.session_date, dt.max.time())

        lines = self.env['sale.order.line'].search([
            ('company_id', '=', self.company_id.id),
            ('order_id.date_order', '>=', start),
            ('order_id.date_order', '<=', end),
            ('am_reference', '!=', False),
            ('am_reference', '!=', ''),
            ('state', 'in', ['sale', 'done']),
        ])

        if not lines:
            return {
                'type': 'ir.actions.act_window.message',
                'title': 'Notification',
                'message': 'No discount vouchers found for this session',
                'close_button_title': 'Close',
            }

        wiz = self.env['wiz.discount.voucher.list'].create({
            'session_date': self.session_date,
            'company_id': self.company_id.id,
            'line_ids': [(0, 0, {'sale_line_id': line.id}) for line in lines],
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Discount Vouchers',
            'res_model': 'wiz.discount.voucher.list',
            'view_mode': 'form',
            'target': 'new',
            'res_id': wiz.id,
        }


class SaleSessionJournalSummary(models.Model):
    _name = 'amore.sale.session.journal_summary'
    _description = 'Sale Session Journal Summary'
    _order = 'journal_id'

    amore_session_id = fields.Many2one('amore.sale.session', string='Sale Session', ondelete='cascade')
    journal_id = fields.Many2one('account.journal', string='Journal')
    amount = fields.Float('Amount')

    def show_payment(self):
        self.ensure_one()
        session = self.amore_session_id
        payments = self.env['account.payment'].search([
            ('company_id', '=', session.company_id.id),
            ('journal_id', '=', self.journal_id.id),
            ('date', '=', session.session_date),
            ('state', '=', 'posted'),
        ])
        return {
            'type': 'ir.actions.act_window',
            'name': f'Payments - {self.journal_id.name}',
            'res_model': 'account.payment',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', payments.ids)],
            'target': 'current',
        }


class SaleSessionJournalTerminalSummary(models.Model):
    _name = 'amore.sale.session.journal_terminal_summary'
    _description = 'Sale Session Journal Terminal Summary'
    _order = 'journal_id, terminal_name'

    amore_session_id = fields.Many2one('amore.sale.session', string='Sale Session', ondelete='cascade')
    journal_id = fields.Many2one('account.journal', string='Journal')
    terminal_ref_id = fields.Integer('POS Terminal ID')
    terminal_name = fields.Char('POS Terminal')
    amount = fields.Float('Amount')

    def show_payment(self):
        self.ensure_one()
        session = self.amore_session_id
        domain = [
            ('company_id', '=', session.company_id.id),
            ('journal_id', '=', self.journal_id.id),
            ('date', '=', session.session_date),
            ('state', '=', 'posted'),
        ]
        if 'terminal_id' in self.env['account.payment']._fields:
            if self.terminal_ref_id:
                domain.append(('terminal_id', '=', self.terminal_ref_id))
            else:
                domain.append(('terminal_id', '=', False))
        payments = self.env['account.payment'].search(domain)
        return {
            'type': 'ir.actions.act_window',
            'name': f'Payments - {self.journal_id.name} / {self.terminal_name or "No POS Terminal"}',
            'res_model': 'account.payment',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', payments.ids)],
            'target': 'current',
        }
