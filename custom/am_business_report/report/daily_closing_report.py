# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from datetime import timedelta, datetime


class ReportDailyClosing(models.AbstractModel):
    _name = 'report.am_business_report.report_daily_closing'
    _description = 'Daily Closing Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        wizard = self.env['am.daily.closing.report.wizard'].browse(docids)
        if wizard:
            company_id = wizard.company_id.id
            date_start = wizard.date_start
            date_end = wizard.date_end
        else:
             # Fallback or error if not called via wizard in old way
             return {}

        return self._get_daily_data(date_start, date_end, company_id, docids=docids, data=data)

    @api.model
    def get_terminals(self, company_id):
        """Return the POS terminals selectable for the given branch/company
        (company-specific terminals plus company-agnostic ones)."""
        terminals = self.env['am.pos.terminal'].search([
            '|', ('company_id', '=', False), ('company_id', '=', company_id),
        ])
        return [{'id': t.id, 'name': t.name} for t in terminals]

    @api.model
    def get_daily_closing_data(self, date_start, date_end, company_id, terminal_id=None):
        """
        API method called by Client Action
        """
        # Ensure dates are Date objects if passed as strings
        if isinstance(date_start, str):
            date_start = fields.Date.from_string(date_start)
        if isinstance(date_end, str):
            date_end = fields.Date.from_string(date_end)

        data = self._get_daily_data(date_start, date_end, company_id, terminal_id=terminal_id)
        
        # Format dates as strings for JSON
        formatted_data = {
            'dates': [d.strftime('%Y-%m-%d') for d in data['dates']],
            'journals': [{'id': j.id, 'name': j.name} for j in data['journals']],
            'terminals': data.get('terminals', []),
            'terminal_report_data': {
                d.strftime('%Y-%m-%d'): vals
                for d, vals in data.get('terminal_report_data', {}).items()
            },
            'report_data': { d.strftime('%Y-%m-%d'): vals for d, vals in data['report_data'].items() }
        }
        return formatted_data

    def _get_terminal_by_move_map(self, move_lines):
        payments = self.env['account.payment'].search([
            ('move_id', 'in', move_lines.mapped('move_id').ids),
        ])
        return {payment.move_id.id: payment.terminal_id for payment in payments}

    def _get_move_line_terminal(self, line, payment_terminal_by_move):
        return line.move_id.terminal_id or payment_terminal_by_move.get(line.move_id.id)

    def _get_terminal_name(self, terminal):
        return terminal.name if terminal else _('No POS Terminal')

    @api.model
    def get_daily_details(self, date, company_id, terminal_id=None):
        """
        API method called by Client Action for single day details
        """
        if isinstance(date, str):
            date = fields.Date.from_string(date)

        company = self.env['res.company'].browse(company_id)
        
        # 1. Journals and Accounts
        journals = self.env['account.journal'].search([
            ('type', 'in', ['cash', 'bank']),
            ('company_id', '=', company.id)
        ])
        
        # journal_id -> name (used to resolve journal from move line's journal_id field,
        # which is more reliable than account_id when outstanding transit accounts are shared)
        journal_id_to_name = {}
        target_account_ids = []
        seen_account_ids = set()

        # In Odoo 16, outstanding transit accounts are on the company as fallback, and can be
        # overridden per journal via payment method lines (inbound/outbound_payment_method_line_ids).
        # We need all of them so unreconciled payments are captured.
        for acct in [
            company.account_journal_payment_debit_account_id,
            company.account_journal_payment_credit_account_id,
        ]:
            if acct and acct.id not in seen_account_ids:
                seen_account_ids.add(acct.id)
                target_account_ids.append(acct.id)

        for journal in journals:
            journal_id_to_name[journal.id] = journal.name
            # Final cash/bank account
            if journal.default_account_id and journal.default_account_id.id not in seen_account_ids:
                seen_account_ids.add(journal.default_account_id.id)
                target_account_ids.append(journal.default_account_id.id)
            # Journal-specific outstanding accounts (override of company default)
            for pml in journal.inbound_payment_method_line_ids + journal.outbound_payment_method_line_ids:
                if pml.payment_account_id and pml.payment_account_id.id not in seen_account_ids:
                    seen_account_ids.add(pml.payment_account_id.id)
                    target_account_ids.append(pml.payment_account_id.id)

        # 2. Fetch Moves
        domain = [
            ('account_id', 'in', target_account_ids),
            ('date', '=', date),
            ('company_id', '=', company.id),
            ('parent_state', '=', 'posted'),
        ]
        move_lines = self.env['account.move.line'].search(domain)
        payment_terminal_by_move = self._get_terminal_by_move_map(move_lines)

        # 3. Process Data
        summary = {j.name: 0.0 for j in journals}
        terminal_summary = {}
        moves_data = {} # move_id -> { name: str, amounts: {j_name: amount} }

        for line in move_lines:
            # Resolve journal by journal_id on the move line (accurate even when outstanding
            # accounts are shared across multiple journals)
            j_name = journal_id_to_name.get(line.journal_id.id)
            if not j_name:
                continue

            terminal = self._get_move_line_terminal(line, payment_terminal_by_move)
            # Optional filter: restrict to a single POS terminal
            if terminal_id and (not terminal or terminal.id != terminal_id):
                continue

            amount = line.balance
            terminal_name = self._get_terminal_name(terminal)
            summary[j_name] += amount
            terminal_summary.setdefault(
                terminal_name,
                {journal.name: 0.0 for journal in journals},
            )
            terminal_summary[terminal_name][j_name] += amount
            
            move_key = line.move_id.id
            if move_key not in moves_data:
                # Find Invoice Name
                invoice_names = []
                # Look for sibling lines (Receivable/Payable) involved in reconciliation
                # We access the move and its lines. 
                # Note: line.move_id.line_ids includes 'line' itself, but 'line' is Cash/Bank so usually not reconciled against Invoice directly (unless it's a bank statement matching).
                # Usually Payment/Receipt has a Receivable/Payable line.
                for move_line in line.move_id.line_ids:
                    if move_line.account_id.account_type in ('asset_receivable', 'liability_payable'):
                         # Check partial reconciliations
                         # If we are Credit (Payment), we look for Debit info (Invoice) in matched_debit_ids (if we are the credit side of the partial)
                         # Actually matched_debit_ids means 'this line is the credit line in the partial'. 
                         # matched_credit_ids means 'this line is the debit line in the partial'.
                         
                         partners_lines = move_line.matched_debit_ids.debit_move_id + move_line.matched_credit_ids.credit_move_id
                         for pl in partners_lines:
                             if pl.move_id != line.move_id:
                                 invoice_names.append(pl.move_id.name)
                
                invoice_name_str = ", ".join(list(set(invoice_names)))
                
                moves_data[move_key] = {
                    'name': line.move_id.name,
                    'invoice_name': invoice_name_str,
                    'terminal_name': terminal_name,
                    'amounts': {j.name: 0.0 for j in journals},
                    'total': 0.0
                }
            
            moves_data[move_key]['amounts'][j_name] += amount
            moves_data[move_key]['total'] += amount

        # Convert moves dictionary to list
        moves_list = list(moves_data.values())
        # Sort by Name
        moves_list.sort(key=lambda x: x['name'])
        
        return {
            'journals': [{'id': j.id, 'name': j.name} for j in journals],
            'summary': summary,
            'terminal_summary': terminal_summary,
            'moves': moves_list
        }

    @api.model
    def get_session_notes(self, date, company_id):
        """
        Return all non-empty session notes for the given date and company,
        concatenated with a newline separator.
        """
        if isinstance(date, str):
            date = fields.Date.from_string(date)
        sessions = self.env['amore.sale.session'].search([
            ('company_id', '=', company_id),
            ('session_date', '=', date),
        ])
        notes = [s.note for s in sessions if s.note]
        return '\n'.join(notes)

    def _get_daily_data(self, date_start, date_end, company_id, terminal_id=None, docids=None, data=None):
        company = self.env['res.company'].browse(company_id)
        
        # Identify Cash/Bank journals for the company
        journals = self.env['account.journal'].search([
            ('type', 'in', ['cash', 'bank']),
            ('company_id', '=', company.id)
        ])
        
        # Build target accounts: include the final cash/bank account AND the outstanding transit
        # accounts so that unreconciled payments are captured in addition to reconciled ones.
        # In Odoo 16, outstanding accounts live on the company (as fallback) and can be overridden
        # per journal via inbound/outbound_payment_method_line_ids[*].payment_account_id.
        target_account_ids = []
        seen_account_ids = set()

        for acct in [
            company.account_journal_payment_debit_account_id,
            company.account_journal_payment_credit_account_id,
        ]:
            if acct and acct.id not in seen_account_ids:
                seen_account_ids.add(acct.id)
                target_account_ids.append(acct.id)

        for journal in journals:
            if journal.default_account_id and journal.default_account_id.id not in seen_account_ids:
                seen_account_ids.add(journal.default_account_id.id)
                target_account_ids.append(journal.default_account_id.id)
            for pml in journal.inbound_payment_method_line_ids + journal.outbound_payment_method_line_ids:
                if pml.payment_account_id and pml.payment_account_id.id not in seen_account_ids:
                    seen_account_ids.add(pml.payment_account_id.id)
                    target_account_ids.append(pml.payment_account_id.id)

        # Fetch move lines
        if not target_account_ids:
             return {
                'doc_ids': docids,
                'doc_model': 'am.daily.closing.report.wizard' if docids else None,
                'docs': None,
                'dates': [],
                'journals': [],
                'terminals': [],
                'terminal_report_data': {},
                'report_data': {},
                'company': company,
                'error_message': _("No default accounts found for Cash/Bank journals in this branch.")
            }

        domain = [
            ('account_id', 'in', target_account_ids),
            ('date', '>=', date_start),
            ('date', '<=', date_end),
            ('company_id', '=', company.id),
            ('parent_state', '=', 'posted'),
        ]
        
        move_lines = self.env['account.move.line'].search(domain)
        payment_terminal_by_move = self._get_terminal_by_move_map(move_lines)
        
        # Aggregate data: { date: { journal_name: amount } }
        aggregated_data = {}
        terminal_report_data = {}
        terminal_names = []
        
        date_list = []
        current_date = date_start
        while current_date <= date_end:
            date_list.append(current_date)
            aggregated_data[current_date] = {j.name: 0.0 for j in journals}
            terminal_report_data[current_date] = {}
            current_date += timedelta(days=1)
            
        # Resolve journal name from journal_id on the move line (accurate even when outstanding
        # transit accounts are shared across multiple journals)
        journal_id_to_name = {j.id: j.name for j in journals}

        for line in move_lines:
            d = line.date
            if d in aggregated_data:
                j_name = journal_id_to_name.get(line.journal_id.id)
                if j_name:
                    terminal = self._get_move_line_terminal(line, payment_terminal_by_move)
                    # Optional filter: restrict to a single POS terminal
                    if terminal_id and (not terminal or terminal.id != terminal_id):
                        continue
                    terminal_name = self._get_terminal_name(terminal)
                    if terminal_name not in terminal_names:
                        terminal_names.append(terminal_name)
                    terminal_report_data[d].setdefault(
                        terminal_name,
                        {journal.name: 0.0 for journal in journals},
                    )
                    aggregated_data[d][j_name] += line.balance
                    terminal_report_data[d][terminal_name][j_name] += line.balance
                    
        return {
            'doc_ids': docids,
            'doc_model': 'am.daily.closing.report.wizard' if docids else None,
            'docs': None,
            'dates': date_list,
            'journals': journals,
            'terminals': [{'name': name} for name in sorted(terminal_names)],
            'terminal_report_data': terminal_report_data,
            'report_data': aggregated_data,
            'company': company,
        }
