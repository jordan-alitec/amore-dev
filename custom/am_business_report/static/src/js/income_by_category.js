/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";
import { formatMonetary } from "@web/views/fields/formatters";
import { session } from "@web/session";

export class IncomeByCategoryReport extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            reportData: [],
            availablePeriods: [],
            selectedPeriod: null,
            loading: true,
            dailyReportData: [],
            selectedDate: moment().format('YYYY-MM-DD'),
            dailyLoading: true,
        });

        this.companies = [];
        this.categories = [];

        onWillStart(async () => {
            // Fetch companies
            const companies = await this.orm.searchRead("res.company", [], ["id", "name"]);
            this.companies = companies.sort((a, b) => a.name.localeCompare(b.name));

            // Fetch product categories - only the predefined ones from am_master
            const categoryNames = [
                "1- Wellness Package",
                "2- Wellness Product",
                "3- Fitness Package",
                "4- Fitness Product",
                "5- PT Package",
                "6- Other"
            ];
            const categories = await this.orm.searchRead(
                "product.category",
                [['name', 'in', categoryNames]],
                ["id", "name"],
                { order: "name" }
            );
            this.categories = categories;

            // Fetch available periods from daily.sales.report
            await this.loadAvailablePeriods();
            await this.loadDailyReportData();

            // Load data for the most recent period
            if (this.state.availablePeriods.length > 0) {
                this.state.selectedPeriod = this.state.availablePeriods[0].key;
                await this.loadReportData();
            }

            this.state.loading = false;
        });
    }

    async loadAvailablePeriods() {
        // Get distinct year-month combinations from the database
        const data = await this.orm.readGroup(
            "daily.sales.report",
            [],
            ["date"],
            ["date:month"],
            { lazy: false, orderby: "date:month desc" }
        );

        this.state.availablePeriods = data.map(item => {
            const dateStr = item["date:month"];
            // dateStr format is like "January 2026" or similar
            const date = moment(dateStr, "MMMM YYYY");
            return {
                key: date.format("YYYY-MM"),
                label: date.format("MMMM YYYY"),
                year: date.year(),
                month: date.month() + 1, // moment months are 0-indexed
            };
        });
    }

    async loadReportData() {
        if (!this.state.selectedPeriod) {
            this.state.reportData = [];
            return;
        }

        this.state.loading = true;

        // Parse selected period
        const [year, month] = this.state.selectedPeriod.split("-");
        const startDate = moment(`${year}-${month}-01`).startOf('month').format('YYYY-MM-DD');
        const endDate = moment(`${year}-${month}-01`).endOf('month').format('YYYY-MM-DD');

        // Fetch sales data grouped by company and category
        const data = await this.orm.readGroup(
            "daily.sales.report",
            [
                ['date', '>=', startDate],
                ['date', '<=', endDate]
            ],
            ["tendered_amount"],
            ["company_id", "product_category_id"],
            { lazy: false }
        );

        // Build pivot table structure
        const pivotData = {};

        // Initialize all categories
        this.categories.forEach(category => {
            pivotData[category.id] = {
                category_id: category.id,
                category_name: category.name,
                totals: {},
                total: 0
            };

            // Initialize all companies for this category
            this.companies.forEach(company => {
                pivotData[category.id].totals[company.id] = 0;
            });
        });

        // Populate with actual data
        data.forEach(item => {
            if (item.company_id && item.product_category_id) {
                const companyId = item.company_id[0];
                const categoryId = item.product_category_id[0];
                const amount = item.tendered_amount || 0;

                if (pivotData[categoryId]) {
                    pivotData[categoryId].totals[companyId] = amount;
                    pivotData[categoryId].total += amount;
                }
            }
        });

        // Convert to array and calculate grand total
        this.state.reportData = Object.values(pivotData);

        this.state.loading = false;
    }

    async onPeriodChange(ev) {
        this.state.selectedPeriod = ev.target.value;
        await this.loadReportData();
    }

    formatCurrency(amount) {
        return formatMonetary(amount, { currencyId: session.company_currency_id });
    }

    getGrandTotal() {
        return this.state.reportData.reduce((sum, row) => sum + row.total, 0);
    }

    getCompanyTotal(companyId) {
        return this.state.reportData.reduce((sum, row) => sum + (row.totals[companyId] || 0), 0);
    }

    async loadDailyReportData() {
        if (!this.state.selectedDate) {
            this.state.dailyReportData = [];
            return;
        }

        this.state.dailyLoading = true;

        // Fetch sales data grouped by company and category for the specific date
        const data = await this.orm.readGroup(
            "daily.sales.report",
            [
                ['date', '=', this.state.selectedDate]
            ],
            ["tendered_amount"],
            ["company_id", "product_category_id"],
            { lazy: false }
        );

        // Build pivot table structure
        const pivotData = {};

        // Initialize all categories
        this.categories.forEach(category => {
            pivotData[category.id] = {
                category_id: category.id,
                category_name: category.name,
                totals: {},
                total: 0
            };

            // Initialize all companies for this category
            this.companies.forEach(company => {
                pivotData[category.id].totals[company.id] = 0;
            });
        });

        // Populate with actual data
        data.forEach(item => {
            if (item.company_id && item.product_category_id) {
                const companyId = item.company_id[0];
                const categoryId = item.product_category_id[0];
                const amount = item.tendered_amount || 0;

                if (pivotData[categoryId]) {
                    pivotData[categoryId].totals[companyId] = amount;
                    pivotData[categoryId].total += amount;
                }
            }
        });

        this.state.dailyReportData = Object.values(pivotData);
        this.state.dailyLoading = false;
    }

    async onDateChange(ev) {
        this.state.selectedDate = ev.target.value;
        await this.loadDailyReportData();
    }

    getDailyGrandTotal() {
        return this.state.dailyReportData.reduce((sum, row) => sum + row.total, 0);
    }

    getDailyCompanyTotal(companyId) {
        return this.state.dailyReportData.reduce((sum, row) => sum + (row.totals[companyId] || 0), 0);
    }
}

IncomeByCategoryReport.template = "am_business_report.IncomeByCategoryReport";

registry.category("actions").add("am_business_report.income_by_category", IncomeByCategoryReport);
