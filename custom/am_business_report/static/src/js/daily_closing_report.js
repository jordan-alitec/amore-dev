/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";
import { formatMonetary } from "@web/views/fields/formatters";
import { session } from "@web/session";

export class DailyClosingReport extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            reportData: [],
            terminalReportData: {},
            dates: [],
            journals: [],
            terminals: [],
            terminalOptions: [],
            selectedTerminalId: null,
            selectedCompanyId: null,
            selectedDate: null,
            selectedDateStart: null,
            selectedDateEnd: null,
            dayDetails: null,
            sessionNotes: '',
            loading: true,
            loadingDetails: false,
        });

        this.companies = [];

        onWillStart(async () => {
            // Fetch companies
            const companies = await this.orm.searchRead("res.company", [], ["id", "name", "currency_id"]);
            this.companies = companies.sort((a, b) => a.name.localeCompare(b.name));

            // Default company = current company
            const currentCompanyId = session.user_companies.current_company;
            if (this.companies.find(c => c.id === currentCompanyId)) {
                this.state.selectedCompanyId = currentCompanyId;
            } else if (this.companies.length > 0) {
                this.state.selectedCompanyId = this.companies[0].id;
            }

            // Default range = last 7 days (end = today). Details section follows the end date.
            this.state.selectedDateEnd = moment().format('YYYY-MM-DD');
            this.state.selectedDateStart = moment().subtract(6, 'days').format('YYYY-MM-DD');
            this.state.selectedDate = this.state.selectedDateEnd;

            // Terminal options for the selected branch (default: all terminals)
            await this.loadTerminals();

            // Load data
            await this.loadAllData();

            this.state.loading = false;
        });
    }

    async loadAllData() {
        if (!this.state.selectedDate || !this.state.selectedCompanyId) {
            return;
        }

        // Parallel load? Or sequential? Sequential is safer for state consistency but parallel is faster.
        // Let's do parallel
        await Promise.all([
            this.loadReportData(),
            this.loadDayDetails(),
            this.loadSessionNotes(),
        ]);
    }

    async loadReportData() {
        if (!this.state.selectedDateStart || !this.state.selectedDateEnd || !this.state.selectedCompanyId) {
            this.state.reportData = {};
            this.state.terminalReportData = {};
            this.state.dates = [];
            this.state.journals = [];
            this.state.terminals = [];
            return;
        }

        this.state.loading = true;

        // Use the user-selected date range
        const dateStart = this.state.selectedDateStart;
        const dateEnd = this.state.selectedDateEnd;

        try {
            const result = await this.orm.call(
                "report.am_business_report.report_daily_closing",
                "get_daily_closing_data",
                [],
                {
                    date_start: dateStart,
                    date_end: dateEnd,
                    company_id: parseInt(this.state.selectedCompanyId),
                    terminal_id: this.state.selectedTerminalId ? parseInt(this.state.selectedTerminalId) : false,
                }
            );

            this.state.reportData = result.report_data;
            this.state.terminalReportData = result.terminal_report_data || {};
            this.state.dates = result.dates;
            this.state.journals = result.journals; // List of {id, name}
            this.state.terminals = result.terminals || []; // List of {name}
        } catch (e) {
            console.error("Error fetching report data", e);
            this.state.reportData = {};
            this.state.terminalReportData = {};
        }

        this.state.loading = false;
    }

    async loadDayDetails() {
        if (!this.state.selectedDate || !this.state.selectedCompanyId) {
            this.state.dayDetails = null;
            return;
        }

        this.state.loadingDetails = true;
        try {
            const result = await this.orm.call(
                "report.am_business_report.report_daily_closing",
                "get_daily_details",
                [],
                {
                    date: this.state.selectedDate,
                    company_id: parseInt(this.state.selectedCompanyId),
                    terminal_id: this.state.selectedTerminalId ? parseInt(this.state.selectedTerminalId) : false,
                }
            );
            this.state.dayDetails = result;
        } catch (e) {
            console.error("Error fetching day details", e);
            this.state.dayDetails = null;
        }
        this.state.loadingDetails = false;
    }

    async loadSessionNotes() {
        if (!this.state.selectedDate || !this.state.selectedCompanyId) {
            this.state.sessionNotes = '';
            return;
        }
        try {
            const notes = await this.orm.call(
                "report.am_business_report.report_daily_closing",
                "get_session_notes",
                [],
                {
                    date: this.state.selectedDate,
                    company_id: parseInt(this.state.selectedCompanyId),
                }
            );
            this.state.sessionNotes = notes || '';
        } catch (e) {
            console.error("Error fetching session notes", e);
            this.state.sessionNotes = '';
        }
    }

    async loadTerminals() {
        if (!this.state.selectedCompanyId) {
            this.state.terminalOptions = [];
            return;
        }
        try {
            this.state.terminalOptions = await this.orm.call(
                "report.am_business_report.report_daily_closing",
                "get_terminals",
                [],
                { company_id: parseInt(this.state.selectedCompanyId) }
            );
        } catch (e) {
            console.error("Error fetching terminals", e);
            this.state.terminalOptions = [];
        }
    }

    async onCompanyChange(ev) {
        this.state.selectedCompanyId = ev.target.value;
        // Branch changed -> refresh terminal options and reset to "all terminals"
        this.state.selectedTerminalId = null;
        await this.loadTerminals();
        await this.loadAllData();
    }

    async onTerminalChange(ev) {
        this.state.selectedTerminalId = ev.target.value || null;
        await this.loadAllData();
    }

    async onDateStartChange(ev) {
        this.state.selectedDateStart = ev.target.value;
        await this.loadReportData();
    }

    async onDateEndChange(ev) {
        this.state.selectedDateEnd = ev.target.value;
        // The single-day Details section follows the range's end date
        this.state.selectedDate = ev.target.value;
        await this.loadAllData();
    }

    formatCurrency(amount) {
        const company = this.companies.find(c => c.id == this.state.selectedCompanyId);
        const currencyId = company ? company.currency_id[0] : session.company_currency_id;
        return formatMonetary(amount, { currencyId: currencyId });
    }

    getDateTotal(date) {
        let total = 0;
        const dayData = this.state.reportData[date] || {};
        this.state.journals.forEach(j => {
            total += (dayData[j.name] || 0);
        });
        return total;
    }

    getJournalTotal(journalName) {
        let total = 0;
        this.state.dates.forEach(date => {
            const dayData = this.state.reportData[date] || {};
            total += (dayData[journalName] || 0);
        });
        return total;
    }

    getGrandTotal() {
        let total = 0;
        this.state.dates.forEach(date => {
            total += this.getDateTotal(date);
        });
        return total;
    }

    getTerminalRows() {
        const rows = [];
        this.state.dates.forEach(date => {
            const terminalData = this.state.terminalReportData[date] || {};
            Object.entries(terminalData).forEach(([terminalName, journalAmounts]) => {
                rows.push({ date, terminalName, journalAmounts });
            });
        });
        return rows;
    }

    getTerminalRowTotal(row) {
        return this.state.journals.reduce((total, journal) => {
            return total + (row.journalAmounts[journal.name] || 0);
        }, 0);
    }

    getTerminalJournalTotal(journalName) {
        return this.getTerminalRows().reduce((total, row) => {
            return total + (row.journalAmounts[journalName] || 0);
        }, 0);
    }

    getTerminalGrandTotal() {
        return this.getTerminalRows().reduce((total, row) => {
            return total + this.getTerminalRowTotal(row);
        }, 0);
    }

    getDetailJournalTotal(journalName) {
        if (!this.state.dayDetails) return 0;
        return this.state.dayDetails.summary[journalName] || 0;
    }

    getDetailGrandTotal() {
        if (!this.state.dayDetails) return 0;
        return Object.values(this.state.dayDetails.summary).reduce((a, b) => a + b, 0);
    }

    downloadTrendCSV() {
        // Export the main trend table (date range) to CSV
        const journals = this.state.journals;
        let csvContent = "";

        // Header
        let headerRow = ['"Date"'];
        journals.forEach(j => headerRow.push(`"${j.name}"`));
        headerRow.push('"Total"');
        csvContent += headerRow.join(",") + "\r\n";

        // One row per date
        this.state.dates.forEach(date => {
            const dayData = this.state.reportData[date] || {};
            let row = [`"${date}"`];
            journals.forEach(j => row.push((dayData[j.name] || 0).toFixed(2)));
            row.push(this.getDateTotal(date).toFixed(2));
            csvContent += row.join(",") + "\r\n";
        });

        // Grand total footer
        let footerRow = ['"Grand Total"'];
        journals.forEach(j => footerRow.push(this.getJournalTotal(j.name).toFixed(2)));
        footerRow.push(this.getGrandTotal().toFixed(2));
        csvContent += footerRow.join(",") + "\r\n";

        const encodedUri = "data:text/csv;charset=utf-8," + encodeURIComponent(csvContent);
        const link = document.createElement("a");
        link.setAttribute("href", encodedUri);
        link.setAttribute("download", `daily_closing_trend_${this.state.selectedDateStart}_to_${this.state.selectedDateEnd}.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    downloadDetailsCSV() {
        if (!this.state.dayDetails) return;

        const data = this.state.dayDetails;
        const journals = data.journals; // List of {id, name}
        const moves = data.moves;

        // 1. Build CSV Content
        let csvContent = "";

        // Header Row
        let headerRow = ['"Payment #"', '"Invoice"', '"POS Terminal"'];
        journals.forEach(j => headerRow.push(`"${j.name}"`));
        headerRow.push('"Total"');
        csvContent += headerRow.join(",") + "\r\n";

        // Data Rows
        moves.forEach(move => {
            let row = [`"${move.name}"`, `"${move.invoice_name || ''}"`, `"${move.terminal_name || ''}"`];
            journals.forEach(j => {
                const amount = move.amounts[j.name] || 0;
                // Format for CSV (maybe plain number is better for Excel, but let's standard)
                // Using generic number if possible, or keeping 2 decimals
                row.push(amount.toFixed(2));
            });
            row.push(move.total.toFixed(2));
            csvContent += row.join(",") + "\r\n";
        });

        // Footer (Totals)
        let footerRow = ['"Total"', '""', '""'];
        journals.forEach(j => {
            const total = this.getDetailJournalTotal(j.name);
            footerRow.push(total.toFixed(2));
        });
        footerRow.push(this.getDetailGrandTotal().toFixed(2));
        csvContent += footerRow.join(",") + "\r\n";

        // 2. Trigger Download
        const encodedUri = "data:text/csv;charset=utf-8," + encodeURIComponent(csvContent);
        const link = document.createElement("a");
        link.setAttribute("href", encodedUri);
        link.setAttribute("download", `daily_closing_details_${this.state.selectedDate}.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }
}

DailyClosingReport.template = "am_business_report.DailyClosingReport";

registry.category("actions").add("am_business_report.daily_closing_client_action", DailyClosingReport);
