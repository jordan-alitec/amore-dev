/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";
import { formatMonetary } from "@web/views/fields/formatters";
import { session } from "@web/session";

export class SalesDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            reportData: [],
            monthlyData: [],
            selectedYear: moment().year(),
            selectedMonth: moment().month(), // 0-11
            selectedCategory: 'all',
        });

        this.months = moment.months();
        this.years = Array.from({ length: 3 }, (_, i) => moment().year() - i);
        this.companies = [];
        this.categories = [];

        onWillStart(async () => {
            const companies = await this.orm.searchRead("res.company", [], ["id", "name"]);
            this.companies = companies.sort((a, b) => a.name.localeCompare(b.name));

            const categoryNames = [
                "1- Wellness Package",
                "2- Wellness Product",
                "3- Fitness Package",
                "4- Fitness Product",
                "5- PT Package",
                "6- Other"
            ];
            this.categories = await this.orm.searchRead("product.category", [['name', 'in', categoryNames]], ["id", "name"]);
            await Promise.all([
                this.loadData(),
                this.loadMonthlyData(),
            ]);
        });
    }

    async loadData() {
        const domain = [
            ['date', '>=', moment().subtract(10, 'days').format('YYYY-MM-DD')]
        ];

        if (this.state.selectedCategory !== 'all') {
            domain.push(['product_category_id', '=', parseInt(this.state.selectedCategory)]);
        }

        // Base data: Group by date and branch
        const data = await this.orm.readGroup(
            "daily.sales.report",
            domain,
            ["tendered_amount"],
            ["date:day", "company_id"],
            { lazy: false, orderby: "date desc" }
        );

        this.state.reportData = this.processPivotData(data);
    }

    async loadMonthlyData() {
        const allMonthlyData = [];
        const baseSelectedDate = moment().year(this.state.selectedYear).month(this.state.selectedMonth);

        // Define mapping once
        const categoryMap = {
            "1- Wellness Package": "wellness_package",
            "2- Wellness Product": "wellness_product",
            "3- Fitness Package": "fitness_package",
            "4- Fitness Product": "fitness_product",
            "5- PT Package": "pt_package"
        };
        const companyIds = this.companies.map(c => c.id);

        // Pre-fetch targets for the years involved?
        // Optimization: Fetch all needed targets in one go if possible, but simplest is to loop logic or just fetch a broad range.
        // Given only 7 months and low volume, looping queries or parallelizing a bit is fine.
        // Let's do a loop for now, but optimize queries if performance is a concern.
        // Actually, let's fetch in parallel to be fast.

        const monthsToFetch = [];
        for (let i = 0; i < 12; i++) {
            monthsToFetch.push(baseSelectedDate.clone().subtract(i, 'months'));
        }

        const fetchMonthData = async (dateObj) => {
            const startDate = dateObj.clone().startOf('month').format('YYYY-MM-DD');
            const endDate = dateObj.clone().endOf('month').format('YYYY-MM-DD');
            const targetMonth = dateObj.format('MM');
            const targetYear = dateObj.year();
            const monthName = dateObj.format('MMMM YYYY');

            const domain = [
                ['date', '>=', startDate],
                ['date', '<=', endDate]
            ];

            if (this.state.selectedCategory !== 'all') {
                domain.push(['product_category_id', '=', parseInt(this.state.selectedCategory)]);
            }

            // 1. Fetch Sales Data
            const dataPromise = this.orm.readGroup(
                "daily.sales.report",
                domain,
                ["tendered_amount"],
                ["company_id"],
                { lazy: false }
            );

            // 2. Fetch Target Data
            let targetDataPromise = Promise.resolve([]);
            let targetSaleTypes = [];
            const selectedCatID = parseInt(this.state.selectedCategory);

            if (this.state.selectedCategory === 'all') {
                targetSaleTypes = Object.values(categoryMap);
            } else {
                const selectedCat = this.categories.find(c => c.id === selectedCatID);
                if (selectedCat && categoryMap[selectedCat.name]) {
                    targetSaleTypes = [categoryMap[selectedCat.name]];
                }
            }

            if (targetSaleTypes.length > 0) {
                targetDataPromise = (async () => {
                    const targets = await this.orm.searchRead(
                        "branch.target",
                        [['year', '=', targetYear], ['company_id', 'in', companyIds]],
                        ['id', 'company_id']
                    );
                    if (targets.length > 0) {
                        const targetIds = targets.map(t => t.id);
                        const targetLines = await this.orm.searchRead(
                            "branch.target.line",
                            [['target_id', 'in', targetIds], ['month', '=', targetMonth], ['sale_type', 'in', targetSaleTypes]],
                            ['target_id', 'target_value']
                        );
                        const targetMap = {};
                        targets.forEach(t => targetMap[t.id] = t.company_id[0]);
                        return targetLines.map(line => ({
                            company_id: targetMap[line.target_id[0]],
                            amount: line.target_value
                        }));
                    }
                    return [];
                })();
            }

            const [data, targetData] = await Promise.all([dataPromise, targetDataPromise]);

            // Process Rows
            // Sales Row
            const salesRow = { id: `${monthName}_sales`, date: monthName, totals: {}, total: 0 };
            data.forEach(item => {
                const companyId = item.company_id[0];
                salesRow.totals[companyId] = item.tendered_amount;
                salesRow.total += item.tendered_amount;
            });

            // Target Row
            const targetRow = { id: `${monthName}_target`, date: "Target", totals: {}, total: 0 };
            targetData.forEach(item => {
                const companyId = item.company_id;
                if (!targetRow.totals[companyId]) targetRow.totals[companyId] = 0;
                targetRow.totals[companyId] += item.amount;
                targetRow.total += item.amount;
            });

            // % Achieved Row
            const percentageRow = { id: `${monthName}_percentage`, date: "% Achieved", totals: {}, total: 0, is_percentage: true };
            this.companies.forEach(company => {
                const sales = salesRow.totals[company.id] || 0;
                const target = targetRow.totals[company.id] || 0;
                percentageRow.totals[company.id] = target !== 0 ? (sales / target) * 100 : 100;
            });
            percentageRow.total = targetRow.total !== 0 ? (salesRow.total / targetRow.total) * 100 : 100;

            // Difference Row
            const diffRow = { id: `${monthName}_diff`, date: "Amount to Target", totals: {}, total: 0, is_diff: true };
            this.companies.forEach(company => {
                const sales = salesRow.totals[company.id] || 0;
                const target = targetRow.totals[company.id] || 0;
                diffRow.totals[company.id] = sales - target;
            });
            diffRow.total = salesRow.total - targetRow.total;

            return [salesRow, targetRow, diffRow, percentageRow];
        };

        // Execute all fetches parallel
        const results = await Promise.all(monthsToFetch.map(date => fetchMonthData(date)));

        // Flatten results with spacers
        results.forEach((block, index) => {
            allMonthlyData.push(...block);
            if (index < results.length - 1) {
                // Add spacer
                allMonthlyData.push({
                    id: `spacer_${index}`,
                    date: '',
                    is_spacer: true
                });
            }
        });

        this.state.monthlyData = allMonthlyData;
    }

    processPivotData(data) {
        // Helper to process raw group data into pivoted structure
        // structure: [ { date: '...', totals: { company_id: amount, ... }, total: row_total }, ... ]
        const rows = {};

        data.forEach(item => {
            const dateKey = item['date:day'] || item.date;
            const companyId = item.company_id[0];
            const amount = item.tendered_amount;

            if (!rows[dateKey]) {
                rows[dateKey] = {
                    date: dateKey,
                    totals: {},
                    total: 0
                };
            }

            rows[dateKey].totals[companyId] = amount;
            rows[dateKey].total += amount;
        });

        // Convert object to array and sort by date descending
        return Object.values(rows).sort((a, b) => new Date(b.date) - new Date(a.date));
    }

    async onYearChange(ev) {
        this.state.selectedYear = parseInt(ev.target.value);
        await this.loadMonthlyData();
    }

    async onMonthChange(ev) {
        this.state.selectedMonth = parseInt(ev.target.value);
        await this.loadMonthlyData();
    }

    async onCategoryChange(ev) {
        this.state.selectedCategory = ev.target.value;
        await Promise.all([
            this.loadData(),
            this.loadMonthlyData()
        ]);
    }

    formatCurrency(amount) {
        return formatMonetary(amount, { currencyId: session.company_currency_id });
    }
}

SalesDashboard.template = "am_business_report.SalesDashboard";

registry.category("actions").add("am_business_report.dashboard", SalesDashboard);
