/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { session } from "@web/session";

export class SalesRankingLeaderboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");

        const now = new Date();
        this.state = useState({
            branches: [],
            productCategories: [],
            allBranches: false,
            selectedBranchId: null,
            selectedCategoryIds: [],
            categorySearch: "",
            categoryDropdownOpen: false,
            periodScope: "month",
            month: now.getMonth() + 1,
            year: now.getFullYear(),
            rankDivision: "total",
            rows: [],
            displayRows: [],
        });

        onWillStart(async () => {
            await this.loadBranches();
            await this.loadProductCategories();
            if (session.company_id) {
                this.state.selectedBranchId = session.company_id;
            } else if (this.state.branches.length) {
                this.state.selectedBranchId = this.state.branches[0].id;
            }
            await this.loadData();
        });

        onWillUnmount(() => {
            if (this._loadTimer) {
                clearTimeout(this._loadTimer);
                this._loadTimer = null;
            }
        });
    }

    /**
     * Anchor date for the domain: first day of month, or first day of year when periodScope is year.
     */
    periodStartString() {
        if (this.state.periodScope === "year") {
            return `${this.state.year}-01-01`;
        }
        const m = String(this.state.month).padStart(2, "0");
        return `${this.state.year}-${m}-01`;
    }

    formatMoney(value) {
        if (value === false || value === null || value === undefined) {
            return "—";
        }
        const n = Number(value);
        if (Number.isNaN(n)) {
            return "—";
        }
        return n.toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }

    formatPct(value) {
        if (value === false || value === null || value === undefined) {
            return "—";
        }
        const n = Number(value);
        if (Number.isNaN(n)) {
            return "—";
        }
        return `${n.toFixed(2)}%`;
    }

    /**
     * When there is no configured target but there are sales, use 1 as denominator
     * so % is not stuck at 0 and ranking by % still behaves sensibly.
     */
    effectiveTarget(sales, target) {
        const s = Number(sales || 0);
        const t = Number(target || 0);
        if (t > 0) {
            return t;
        }
        if (s > 0) {
            return 1;
        }
        return 0;
    }

    branchName(companyId) {
        const id = Array.isArray(companyId) ? companyId[0] : companyId;
        if (!id) {
            return "";
        }
        const b = this.state.branches.find((x) => x.id === id);
        return b ? b.name : "";
    }

    yearOptions() {
        const y = new Date().getFullYear();
        const opts = [];
        for (let i = 0; i < 6; i++) {
            opts.push(y - i);
        }
        return opts;
    }

    monthOptions() {
        return [
            { value: 1, label: "January" },
            { value: 2, label: "February" },
            { value: 3, label: "March" },
            { value: 4, label: "April" },
            { value: 5, label: "May" },
            { value: 6, label: "June" },
            { value: 7, label: "July" },
            { value: 8, label: "August" },
            { value: 9, label: "September" },
            { value: 10, label: "October" },
            { value: 11, label: "November" },
            { value: 12, label: "December" },
        ];
    }

    async loadBranches() {
        const branches = await this.orm.searchRead(
            "res.company",
            [],
            ["id", "name"],
            { order: "name" }
        );
        this.state.branches = branches;
    }

    async loadProductCategories() {
        const categories = await this.orm.searchRead(
            "product.category",
            [],
            ["id", "name"],
            { order: "name" }
        );
        this.state.productCategories = categories;
    }

    normalizedSelectedCategoryIds() {
        return Array.from(
            new Set(
                (this.state.selectedCategoryIds || [])
                    .map((categoryId) => parseInt(categoryId, 10))
                    .filter((categoryId) => Number.isInteger(categoryId) && categoryId > 0)
            )
        );
    }

    selectedProductCategories() {
        const selectedIds = this.normalizedSelectedCategoryIds();
        if (!selectedIds.length) {
            return [];
        }
        const byId = new Map(this.state.productCategories.map((category) => [category.id, category]));
        return selectedIds.map((categoryId) => byId.get(categoryId)).filter(Boolean);
    }

    filteredProductCategories() {
        const query = (this.state.categorySearch || "").trim().toLowerCase();
        if (!query) {
            return this.state.productCategories;
        }
        return this.state.productCategories.filter((category) =>
            (category.name || "").toLowerCase().includes(query)
        );
    }

    updateCategorySelection(categoryIds) {
        this.state.selectedCategoryIds = Array.from(new Set(categoryIds));
        this.scheduleLoadData();
    }

    openCategoryDropdown() {
        this.state.categoryDropdownOpen = true;
    }

    closeCategoryDropdown() {
        this.state.categoryDropdownOpen = false;
        this.state.categorySearch = "";
    }

    onCategoryFieldFocusOut(ev) {
        const nextTarget = ev.relatedTarget;
        if (nextTarget && ev.currentTarget.contains(nextTarget)) {
            return;
        }
        this.closeCategoryDropdown();
    }

    toggleCategory(categoryId) {
        const normalizedId = parseInt(categoryId, 10);
        if (!Number.isInteger(normalizedId) || normalizedId <= 0) {
            return;
        }
        const current = this.normalizedSelectedCategoryIds();
        const next = current.includes(normalizedId)
            ? current.filter((id) => id !== normalizedId)
            : [...current, normalizedId];
        this.updateCategorySelection(next);
    }

    removeCategory(categoryId) {
        const normalizedId = parseInt(categoryId, 10);
        if (!Number.isInteger(normalizedId) || normalizedId <= 0) {
            return;
        }
        const next = this.normalizedSelectedCategoryIds().filter((id) => id !== normalizedId);
        this.updateCategorySelection(next);
    }

    onCategoryOptionClick(ev) {
        this.toggleCategory(ev.currentTarget.dataset.categoryId);
    }

    onCategoryOptionMouseDown(ev) {
        ev.preventDefault();
    }

    onRemoveSelectedCategory(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        this.removeCategory(ev.currentTarget.dataset.categoryId);
    }

    clearCategorySelection(ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        if (!this.state.selectedCategoryIds.length) {
            return;
        }
        this.updateCategorySelection([]);
    }

    openCategoryInput(ev) {
        this.openCategoryDropdown();
        const field = ev.currentTarget.closest(".am-sr-m2m-field");
        setTimeout(() => {
            const input = field ? field.querySelector(".am-sr-m2m-input") : null;
            if (input) {
                input.focus();
            }
        }, 0);
    }

    scheduleLoadData() {
        if (this._loadTimer) {
            clearTimeout(this._loadTimer);
        }
        this._loadTimer = setTimeout(() => {
            this._loadTimer = null;
            this.loadData();
        }, 150);
    }

    async loadData() {
        if (this._loading) {
            return;
        }
        this._loading = true;
        try {
            const periodStart = this.periodStartString();
            const periodKind = this.state.periodScope;
            const selectedCategoryIds = this.normalizedSelectedCategoryIds();
            const rows = await this.orm.call(
                "business.report.sales.ranking",
                "leaderboard_rows_for_period",
                [
                    periodKind,
                    periodStart,
                    this.state.allBranches ? false : this.state.selectedBranchId,
                    this.state.allBranches,
                    selectedCategoryIds,
                ]
            );
            const patchedRows = rows.map((row) => {
                const fitnessSales = Number(row.fitness_sales || 0);
                const wellnessSales = Number(row.wellness_sales || 0);
                const ptSales = Number(row.pt_sales || 0);
                const totalSales = Number(row.total_sales || 0);
                const fitnessTargetRaw = Number(row.fitness_target || 0);
                const wellnessTargetRaw = Number(row.wellness_target || 0);
                const ptTargetRaw = Number(row.pt_target || 0);
                const totalTargetRaw = Number(row.total_target || 0);
                const fitnessTarget = this.effectiveTarget(fitnessSales, fitnessTargetRaw);
                const wellnessTarget = this.effectiveTarget(wellnessSales, wellnessTargetRaw);
                const ptTarget = this.effectiveTarget(ptSales, ptTargetRaw);
                const totalTarget = this.effectiveTarget(totalSales, totalTargetRaw);

                return {
                    ...row,
                    id: row.id || `${row.company_id || 0}_${row.employee_id || 0}_${periodKind}_${periodStart}`,
                    fitness_pct: fitnessTarget > 0 ? (100 * fitnessSales / fitnessTarget) : 0,
                    wellness_pct: wellnessTarget > 0 ? (100 * wellnessSales / wellnessTarget) : 0,
                    pt_pct: ptTarget > 0 ? (100 * ptSales / ptTarget) : 0,
                    total_pct: totalTarget > 0 ? (100 * totalSales / totalTarget) : 0,
                };
            });

            this.state.rows = patchedRows;
            this.recomputeDisplayRows();
        } catch (error) {
            console.error(error);
            this.notification.add("Could not load sales ranking.", { type: "danger" });
            this.state.rows = [];
            this.state.displayRows = [];
        } finally {
            this._loading = false;
        }
    }

    metricFieldByDivision() {
        const map = {
            total: "total_pct",
            fitness: "fitness_pct",
            wellness: "wellness_pct",
            pt: "pt_pct",
        };
        return map[this.state.rankDivision] || "total_pct";
    }

    salesFieldByDivision() {
        const map = {
            total: "total_sales",
            fitness: "fitness_sales",
            wellness: "wellness_sales",
            pt: "pt_sales",
        };
        return map[this.state.rankDivision] || "total_sales";
    }

    targetFieldByDivision() {
        const map = {
            total: "total_target",
            fitness: "fitness_target",
            wellness: "wellness_target",
            pt: "pt_target",
        };
        return map[this.state.rankDivision] || "total_target";
    }

    balanceFieldByDivision() {
        const map = {
            total: "total_balance",
            fitness: "fitness_balance",
            wellness: "wellness_balance",
            pt: "pt_balance",
        };
        return map[this.state.rankDivision] || "total_balance";
    }

    /** Sales amount shown in the main grid (follows Rank By). */
    displaySales(row) {
        const key = this.salesFieldByDivision();
        return Number(row[key] || 0);
    }

    /** Target shown in the main grid (follows Rank By). */
    displayTarget(row) {
        const key = this.targetFieldByDivision();
        return Number(row[key] || 0);
    }

    /** Remaining amount to hit the chosen sales target. */
    displayBalance(row) {
        const key = this.balanceFieldByDivision();
        return Number(row[key] || 0);
    }

    /** % shown in the main grid (follows Rank By). */
    displayPct(row) {
        const map = {
            total: "total_pct",
            fitness: "fitness_pct",
            wellness: "wellness_pct",
            pt: "pt_pct",
        };
        const key = map[this.state.rankDivision] || "total_pct";
        return Number(row[key] || 0);
    }

    columnLabelSales() {
        const labels = {
            total: "Total Sales",
            fitness: "Fitness Sales",
            wellness: "Wellness Sales",
            pt: "PT Sales",
        };
        return labels[this.state.rankDivision] || labels.total;
    }

    columnLabelTarget() {
        const labels = {
            total: "Total Target",
            fitness: "Fitness Target",
            wellness: "Wellness Target",
            pt: "PT Target",
        };
        return labels[this.state.rankDivision] || labels.total;
    }

    columnLabelBalance() {
        const labels = {
            total: "Balance to Hit Sales Target",
            fitness: "Fitness Balance",
            wellness: "Wellness Balance",
            pt: "PT Balance",
        };
        return labels[this.state.rankDivision] || labels.total;
    }

    columnLabelPct() {
        const labels = {
            total: "Total %",
            fitness: "Fitness %",
            wellness: "Wellness %",
            pt: "PT %",
        };
        return labels[this.state.rankDivision] || labels.total;
    }

    recomputeDisplayRows() {
        const metricField = this.metricFieldByDivision();
        const tieSalesField = this.salesFieldByDivision();
        const sorted = [...this.state.rows].sort((a, b) => {
            const aMetric = Number(a[metricField] || 0);
            const bMetric = Number(b[metricField] || 0);
            if (bMetric !== aMetric) {
                return bMetric - aMetric;
            }
            return Number(b[tieSalesField] || 0) - Number(a[tieSalesField] || 0);
        });

        if (this.state.allBranches) {
            const rankByCompany = {};
            this.state.displayRows = sorted.map((row) => {
                const companyId = Array.isArray(row.company_id) ? row.company_id[0] : row.company_id;
                rankByCompany[companyId] = (rankByCompany[companyId] || 0) + 1;
                return { ...row, display_rank: rankByCompany[companyId] };
            });
            return;
        }

        let rank = 0;
        this.state.displayRows = sorted.map((row) => {
            rank += 1;
            return { ...row, display_rank: rank };
        });
    }

    onBranchChange(ev) {
        const v = ev.target.value;
        if (v === "all") {
            this.state.allBranches = true;
            this.state.selectedBranchId = null;
        } else {
            this.state.allBranches = false;
            this.state.selectedBranchId = parseInt(v, 10);
        }
        this.loadData();
    }

    onPeriodScopeChange(ev) {
        this.state.periodScope = ev.target.value;
        this.loadData();
    }

    onMonthChange(ev) {
        this.state.month = parseInt(ev.target.value, 10);
        this.loadData();
    }

    onYearChange(ev) {
        this.state.year = parseInt(ev.target.value, 10);
        this.loadData();
    }

    onRankDivisionChange(ev) {
        this.state.rankDivision = ev.target.value;
        this.recomputeDisplayRows();
    }

    onCategoryChange(ev) {
        const ids = Array.from(ev.target.selectedOptions)
            .map((opt) => parseInt(opt.value, 10))
            .filter((value) => !Number.isNaN(value) && value > 0);
        this.updateCategorySelection(ids);
    }

    onCategorySearchInput(ev) {
        this.state.categorySearch = ev.target.value || "";
        this.openCategoryDropdown();
    }

    onCategorySearchKeydown(ev) {
        if (ev.key === "Escape") {
            ev.preventDefault();
            ev.stopPropagation();
            this.closeCategoryDropdown();
            ev.currentTarget.blur();
        }
    }
}

SalesRankingLeaderboard.template = "am_business_report.sales_ranking_leaderboard";
registry.category("actions").add("am_business_report.sales_ranking_leaderboard", SalesRankingLeaderboard);
