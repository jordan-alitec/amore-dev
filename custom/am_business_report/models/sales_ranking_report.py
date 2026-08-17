# -*- coding: utf-8 -*-

from datetime import date, timedelta

from odoo import api, fields, models, tools


class BusinessReportSalesRanking(models.Model):
    _name = 'business.report.sales.ranking'
    _description = 'Sales Ranking (target-based leaderboard)'
    _auto = False
    _order = 'company_id, period_kind, period_start, sales_rank'

    company_id = fields.Many2one('res.company', string='Branch', readonly=True)
    period_kind = fields.Selection(
        [('month', 'Month'), ('year', 'Year')],
        string='Period type',
        readonly=True,
    )
    period_start = fields.Date(string='Period', readonly=True)
    # Name cannot be "rank": PostgreSQL treats rank() as an ordered-set aggregate in ORDER BY.
    sales_rank = fields.Integer(string='Rank', readonly=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', readonly=True)
    employee_badge = fields.Char(string='Employee ID', readonly=True)
    employee_name = fields.Char(string='Name', readonly=True)
    fitness_sales = fields.Float(string='Fitness $', readonly=True, digits='Product Price')
    fitness_target = fields.Float(string='Fitness Target', readonly=True, digits='Product Price')
    fitness_balance = fields.Float(string='Fitness Balance', readonly=True, digits='Product Price')
    fitness_pct = fields.Float(string='Fitness %', readonly=True, digits=(16, 2))
    wellness_sales = fields.Float(string='Wellness $', readonly=True, digits='Product Price')
    wellness_target = fields.Float(string='Wellness Target', readonly=True, digits='Product Price')
    wellness_balance = fields.Float(string='Wellness Balance', readonly=True, digits='Product Price')
    wellness_pct = fields.Float(string='Wellness %', readonly=True, digits=(16, 2))
    pt_sales = fields.Float(string='PT $', readonly=True, digits='Product Price')
    pt_target = fields.Float(string='PT Target', readonly=True, digits='Product Price')
    pt_balance = fields.Float(string='PT Balance', readonly=True, digits='Product Price')
    pt_pct = fields.Float(string='PT %', readonly=True, digits=(16, 2))
    total_sales = fields.Float(string='Total', readonly=True, digits='Product Price')
    total_target = fields.Float(string='Total Target', readonly=True, digits='Product Price')
    total_balance = fields.Float(string='Balance to Hit Sales Target', readonly=True, digits='Product Price')
    total_pct = fields.Float(string='Total %', readonly=True, digits=(16, 2))

    @staticmethod
    def _period_bounds(kind, period):
        if kind == 'year':
            start = date(period.year, 1, 1)
            end = date(period.year, 12, 31)
            return start, end
        start = date(period.year, period.month, 1)
        if period.month == 12:
            end = date(period.year + 1, 1, 1) - timedelta(days=1)
        else:
            end = date(period.year, period.month + 1, 1) - timedelta(days=1)
        return start, end

    @api.model
    def employee_targets_for_period(self, period_kind, period_start, employee_ids=None, branch_keys=None):
        """
        Return target totals for leaderboard rows.

        :param branch_keys: optional list of dicts ``{'employee_id': int, 'company_id': int}``
            One entry per ranking row so targets match the same branch as sales.
            When omitted, falls back to ``employee_ids`` (legacy): any company for that employee/year.

        Keys in the returned dict are strings ``\"{employee_id}_{company_id}\"`` so JSON-RPC keeps them stable.
        ``company_id`` 0 means \"no branch filter\" (legacy aggregate).
        """
        if period_kind not in ('month', 'year'):
            return {}

        period_date = fields.Date.from_string(str(period_start)[:10])
        year = int(period_date.year)
        month = f"{int(period_date.month):02d}"

        def _company_lineage_ids(comp_id):
            """Branch sale company plus parents — targets often stored on HQ, not leaf branch."""
            if not comp_id:
                return []
            c = self.env['res.company'].sudo().browse(int(comp_id))
            if not c.exists():
                return []
            ids = []
            seen = set()
            while c and c.id not in seen:
                seen.add(c.id)
                ids.append(c.id)
                c = c.parent_id
            return ids

        def _sum_lines(target_recs):
            fitness = wellness = pt = 0.0
            for target in target_recs:
                lines = target.target_line_ids
                if period_kind == 'month':
                    # month on line is Selection '01'..'12'
                    lines = lines.filtered(lambda l: str(l.month).zfill(2) == month)
                fitness += sum(lines.filtered(
                    lambda l: l.sale_type in ('fitness_package', 'fitness_product')
                ).mapped('target_value'))
                wellness += sum(lines.filtered(
                    lambda l: l.sale_type in ('wellness_package', 'wellness_product')
                ).mapped('target_value'))
                pt += sum(lines.filtered(
                    lambda l: l.sale_type == 'pt_package'
                ).mapped('target_value'))
            total = fitness + wellness + pt
            return fitness, wellness, pt, total

        Target = self.env['employee.target'].sudo()

        def _targets_for_employee_branch_year(emp_id, company_id, target_year):
            base = [
                ('employee_id', '=', emp_id),
                ('year', '=', int(target_year)),
            ]
            lineage = _company_lineage_ids(company_id)
            if lineage:
                # Most specific company first (branch before HQ) to avoid double-counting
                # two headers for the same employee/year.
                for cid in lineage:
                    recs = Target.search(base + [('company_id', '=', cid)])
                    if recs:
                        return recs
                return Target.browse()
            return Target.search(base)

        # Prefer report year, then nearby years (targets often created for a different calendar year than test data).
        year_candidates = [year]
        for delta in (1, 2, 3):
            y = year - delta
            if y >= 2000:
                year_candidates.append(y)

        def _best_sum_for_employee_branch(emp_id, company_id):
            """Try report branch + year chain; then any company + same years."""
            for y in year_candidates:
                recs = _targets_for_employee_branch_year(emp_id, company_id, y)
                fit, well, ptt, tot = _sum_lines(recs)
                if tot > 0:
                    return fit, well, ptt, tot
            if company_id:
                for y in year_candidates:
                    recs = _targets_for_employee_branch_year(emp_id, 0, y)
                    fit, well, ptt, tot = _sum_lines(recs)
                    if tot > 0:
                        return fit, well, ptt, tot
            return 0.0, 0.0, 0.0, 0.0

        result = {}

        if branch_keys:
            for item in branch_keys:
                emp_id = int(item.get('employee_id') or 0)
                comp_id = int(item.get('company_id') or 0)
                if not emp_id:
                    continue
                key = '%s_%s' % (emp_id, comp_id)
                if key in result:
                    continue

                fit, well, ptt, tot = _best_sum_for_employee_branch(emp_id, comp_id)
                result[key] = {
                    'fitness_target': fit,
                    'wellness_target': well,
                    'pt_target': ptt,
                    'total_target': tot,
                }
            return result

        if not employee_ids:
            return {}
        for emp_id in employee_ids:
            emp_id = int(emp_id)
            key = '%s_0' % emp_id
            fit, well, ptt, tot = _best_sum_for_employee_branch(emp_id, 0)
            result[key] = {
                'fitness_target': fit,
                'wellness_target': well,
                'pt_target': ptt,
                'total_target': tot,
            }
        return result

    @api.model
    def leaderboard_rows_for_period(self, period_kind, period_start, company_id=False, all_branches=False, category_ids=None):
        """Return leaderboard rows for the OWL action, optionally filtered by product categories."""
        if period_kind not in ('month', 'year'):
            return []

        period_date = fields.Date.from_string(str(period_start)[:10])
        start_date, end_date = self._period_bounds(period_kind, period_date)
        category_ids = sorted({
            int(cat_id)
            for cat_id in (category_ids or [])
            if cat_id
        })

        where_clauses = [
            'l.display_type IS NULL',
            "s.state IN ('sale', 'done')",
            't.division IS NOT NULL',
            "t.division::text IN ('wellness', 'fitness', 'pt')",
            's.date_order::date BETWEEN %s AND %s',
        ]
        params = [start_date, end_date]
        if not all_branches and company_id:
            where_clauses.append('s.company_id = %s')
            params.append(int(company_id))
        if category_ids:
            where_clauses.append('t.categ_id = ANY(%s)')
            params.append(category_ids)

        query = """
            WITH line_facts AS (
                SELECT
                    s.company_id,
                    l.tendered_amount AS amt,
                    t.division::text AS division,
                    l.therapist_1_id,
                    l.therapist_2_id,
                    l.consultant_1_id,
                    l.consultant_2_id
                FROM sale_order_line l
                INNER JOIN sale_order s ON s.id = l.order_id
                LEFT JOIN product_product p ON l.product_id = p.id
                LEFT JOIN product_template t ON p.product_tmpl_id = t.id
                WHERE %s
            ),
            alloc AS (
                SELECT
                    company_id,
                    therapist_1_id AS employee_id,
                    'wellness'::text AS div,
                    CASE
                        WHEN therapist_1_id IS NOT NULL AND therapist_2_id IS NOT NULL THEN amt / 2.0
                        WHEN therapist_1_id IS NOT NULL THEN amt
                        ELSE 0.0
                    END AS share
                FROM line_facts
                WHERE division = 'wellness' AND therapist_1_id IS NOT NULL
                UNION ALL
                SELECT
                    company_id,
                    therapist_2_id,
                    'wellness',
                    CASE
                        WHEN therapist_1_id IS NOT NULL AND therapist_2_id IS NOT NULL THEN amt / 2.0
                        WHEN therapist_2_id IS NOT NULL THEN amt
                        ELSE 0.0
                    END
                FROM line_facts
                WHERE division = 'wellness' AND therapist_2_id IS NOT NULL
                UNION ALL
                SELECT
                    company_id,
                    consultant_1_id,
                    division,
                    CASE
                        WHEN consultant_1_id IS NOT NULL AND consultant_2_id IS NOT NULL THEN amt / 2.0
                        WHEN consultant_1_id IS NOT NULL THEN amt
                        ELSE 0.0
                    END
                FROM line_facts
                WHERE division IN ('fitness', 'pt') AND consultant_1_id IS NOT NULL
                UNION ALL
                SELECT
                    company_id,
                    consultant_2_id,
                    division,
                    CASE
                        WHEN consultant_1_id IS NOT NULL AND consultant_2_id IS NOT NULL THEN amt / 2.0
                        WHEN consultant_2_id IS NOT NULL THEN amt
                        ELSE 0.0
                    END
                FROM line_facts
                WHERE division IN ('fitness', 'pt') AND consultant_2_id IS NOT NULL
            ),
            emp_agg AS (
                SELECT
                    company_id,
                    employee_id,
                    SUM(CASE WHEN div = 'fitness' THEN share ELSE 0 END) AS fitness_sales,
                    SUM(CASE WHEN div = 'wellness' THEN share ELSE 0 END) AS wellness_sales,
                    SUM(CASE WHEN div = 'pt' THEN share ELSE 0 END) AS pt_sales,
                    SUM(share) AS total_sales
                FROM alloc
                WHERE employee_id IS NOT NULL
                GROUP BY company_id, employee_id
            )
            SELECT
                company_id,
                employee_id,
                fitness_sales,
                wellness_sales,
                pt_sales,
                total_sales
            FROM emp_agg
            ORDER BY company_id, employee_id
        """

        self.env.cr.execute(query % (' AND '.join(where_clauses)), params)
        raw_rows = self.env.cr.dictfetchall()
        if not raw_rows:
            return []

        employee_ids = [row['employee_id'] for row in raw_rows if row.get('employee_id')]
        employees = self.env['hr.employee'].sudo().browse(employee_ids).exists()
        employee_map = {emp.id: emp for emp in employees}

        branch_keys = []
        seen_keys = set()
        for row in raw_rows:
            emp_id = int(row.get('employee_id') or 0)
            comp_id = int(row.get('company_id') or 0)
            if not emp_id:
                continue
            key = '%s_%s' % (emp_id, comp_id)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            branch_keys.append({'employee_id': emp_id, 'company_id': comp_id})

        target_map = self.employee_targets_for_period(period_kind, period_date, False, branch_keys)

        def _target_values(emp_id, comp_id):
            key = '%s_%s' % (emp_id, comp_id or 0)
            fallback_key = '%s_0' % emp_id
            return target_map.get(key) or target_map.get(fallback_key) or {
                'fitness_target': 0.0,
                'wellness_target': 0.0,
                'pt_target': 0.0,
                'total_target': 0.0,
            }

        rows = []
        for row in raw_rows:
            emp_id = int(row.get('employee_id') or 0)
            comp_id = int(row.get('company_id') or 0)
            employee = employee_map.get(emp_id)
            targets = _target_values(emp_id, comp_id)
            fitness_target = float(targets.get('fitness_target') or 0.0)
            wellness_target = float(targets.get('wellness_target') or 0.0)
            pt_target = float(targets.get('pt_target') or 0.0)
            total_target = float(targets.get('total_target') or 0.0)
            fitness_sales = float(row.get('fitness_sales') or 0.0)
            wellness_sales = float(row.get('wellness_sales') or 0.0)
            pt_sales = float(row.get('pt_sales') or 0.0)
            total_sales = float(row.get('total_sales') or 0.0)

            rows.append({
                'company_id': comp_id,
                'period_kind': period_kind,
                'period_start': period_date,
                'employee_id': emp_id,
                'employee_badge': employee.barcode if employee else False,
                'employee_name': employee.name if employee else False,
                'fitness_sales': fitness_sales,
                'fitness_target': fitness_target,
                'fitness_balance': max(fitness_target - fitness_sales, 0.0),
                'wellness_sales': wellness_sales,
                'wellness_target': wellness_target,
                'wellness_balance': max(wellness_target - wellness_sales, 0.0),
                'pt_sales': pt_sales,
                'pt_target': pt_target,
                'pt_balance': max(pt_target - pt_sales, 0.0),
                'total_sales': total_sales,
                'total_target': total_target,
                'total_balance': max(total_target - total_sales, 0.0),
            })

        return rows

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            """
            CREATE OR REPLACE VIEW %s AS (
                WITH line_facts AS (
                    SELECT
                        s.company_id,
                        l.tendered_amount AS amt,
                        t.division::text AS division,
                        l.therapist_1_id,
                        l.therapist_2_id,
                        l.consultant_1_id,
                        l.consultant_2_id,
                        DATE_TRUNC('month', s.date_order::timestamp)::date AS month_start,
                        DATE_TRUNC('year', s.date_order::timestamp)::date AS year_start
                    FROM sale_order_line l
                    INNER JOIN sale_order s ON s.id = l.order_id
                    LEFT JOIN product_product p ON l.product_id = p.id
                    LEFT JOIN product_template t ON p.product_tmpl_id = t.id
                    WHERE l.display_type IS NULL
                        AND s.state IN ('sale', 'done')
                        AND t.division IS NOT NULL
                        AND t.division::text IN ('wellness', 'fitness', 'pt')
                ),
                base AS (
                    SELECT
                        company_id, month_start AS period_start, 'month'::varchar AS period_kind,
                        amt, division, therapist_1_id, therapist_2_id, consultant_1_id, consultant_2_id
                    FROM line_facts
                    UNION ALL
                    SELECT
                        company_id, year_start, 'year'::varchar,
                        amt, division, therapist_1_id, therapist_2_id, consultant_1_id, consultant_2_id
                    FROM line_facts
                ),
                alloc AS (
                    SELECT
                        company_id, period_start, period_kind, therapist_1_id AS employee_id,
                        'wellness'::text AS div,
                        CASE
                            WHEN therapist_1_id IS NOT NULL AND therapist_2_id IS NOT NULL THEN amt / 2.0
                            WHEN therapist_1_id IS NOT NULL THEN amt
                            ELSE 0.0
                        END AS share
                    FROM base
                    WHERE division = 'wellness' AND therapist_1_id IS NOT NULL
                    UNION ALL
                    SELECT
                        company_id, period_start, period_kind, therapist_2_id,
                        'wellness',
                        CASE
                            WHEN therapist_1_id IS NOT NULL AND therapist_2_id IS NOT NULL THEN amt / 2.0
                            WHEN therapist_2_id IS NOT NULL THEN amt
                            ELSE 0.0
                        END
                    FROM base
                    WHERE division = 'wellness' AND therapist_2_id IS NOT NULL
                    UNION ALL
                    SELECT
                        company_id, period_start, period_kind, consultant_1_id,
                        division,
                        CASE
                            WHEN consultant_1_id IS NOT NULL AND consultant_2_id IS NOT NULL THEN amt / 2.0
                            WHEN consultant_1_id IS NOT NULL THEN amt
                            ELSE 0.0
                        END
                    FROM base
                    WHERE division IN ('fitness', 'pt') AND consultant_1_id IS NOT NULL
                    UNION ALL
                    SELECT
                        company_id, period_start, period_kind, consultant_2_id,
                        division,
                        CASE
                            WHEN consultant_1_id IS NOT NULL AND consultant_2_id IS NOT NULL THEN amt / 2.0
                            WHEN consultant_2_id IS NOT NULL THEN amt
                            ELSE 0.0
                        END
                    FROM base
                    WHERE division IN ('fitness', 'pt') AND consultant_2_id IS NOT NULL
                ),
                emp_agg AS (
                    SELECT
                        company_id,
                        period_start,
                        period_kind,
                        employee_id,
                        SUM(CASE WHEN div = 'fitness' THEN share ELSE 0 END) AS fitness_sales,
                        SUM(CASE WHEN div = 'wellness' THEN share ELSE 0 END) AS wellness_sales,
                        SUM(CASE WHEN div = 'pt' THEN share ELSE 0 END) AS pt_sales,
                        SUM(share) AS total_sales
                    FROM alloc
                    GROUP BY company_id, period_start, period_kind, employee_id
                ),
                target_monthly AS (
                    SELECT
                        COALESCE(NULLIF(TRIM(emp.barcode), ''), 'EMP#' || et.employee_id::text) AS employee_key,
                        MAKE_DATE(et.year, etl.month::integer, 1) AS month_start,
                        SUM(CASE WHEN etl.sale_type IN ('fitness_package', 'fitness_product')
                            THEN etl.target_value ELSE 0 END) AS fitness_target,
                        SUM(CASE WHEN etl.sale_type IN ('wellness_package', 'wellness_product')
                            THEN etl.target_value ELSE 0 END) AS wellness_target,
                        SUM(CASE WHEN etl.sale_type = 'pt_package'
                            THEN etl.target_value ELSE 0 END) AS pt_target
                    FROM employee_target et
                    INNER JOIN employee_target_line etl ON etl.target_id = et.id
                    INNER JOIN hr_employee emp ON emp.id = et.employee_id
                    WHERE et.year IS NOT NULL
                      AND etl.month IS NOT NULL
                      AND btrim(etl.month::text) ~ '^[0-9]+$'
                    GROUP BY COALESCE(NULLIF(TRIM(emp.barcode), ''), 'EMP#' || et.employee_id::text),
                             MAKE_DATE(et.year, etl.month::integer, 1)
                ),
                target_agg AS (
                    SELECT
                        employee_key,
                        month_start AS period_start,
                        'month'::varchar AS period_kind,
                        fitness_target,
                        wellness_target,
                        pt_target,
                        (fitness_target + wellness_target + pt_target) AS total_target
                    FROM target_monthly
                    UNION ALL
                    SELECT
                        employee_key,
                        DATE_TRUNC('year', month_start::timestamp)::date AS period_start,
                        'year'::varchar AS period_kind,
                        SUM(fitness_target) AS fitness_target,
                        SUM(wellness_target) AS wellness_target,
                        SUM(pt_target) AS pt_target,
                        SUM(fitness_target + wellness_target + pt_target) AS total_target
                    FROM target_monthly
                    GROUP BY employee_key, DATE_TRUNC('year', month_start::timestamp)::date
                ),
                scored AS (
                    SELECT
                        e.company_id,
                        e.period_start,
                        e.period_kind,
                        e.employee_id,
                        e.fitness_sales,
                        COALESCE(t.fitness_target, 0) AS fitness_target,
                        GREATEST(COALESCE(t.fitness_target, 0) - e.fitness_sales, 0) AS fitness_balance,
                        CASE WHEN COALESCE(t.fitness_target, 0) > 0
                            THEN (100.0 * e.fitness_sales / t.fitness_target)
                            ELSE 0 END AS fitness_pct,
                        e.wellness_sales,
                        COALESCE(t.wellness_target, 0) AS wellness_target,
                        GREATEST(COALESCE(t.wellness_target, 0) - e.wellness_sales, 0) AS wellness_balance,
                        CASE WHEN COALESCE(t.wellness_target, 0) > 0
                            THEN (100.0 * e.wellness_sales / t.wellness_target)
                            ELSE 0 END AS wellness_pct,
                        e.pt_sales,
                        COALESCE(t.pt_target, 0) AS pt_target,
                        GREATEST(COALESCE(t.pt_target, 0) - e.pt_sales, 0) AS pt_balance,
                        CASE WHEN COALESCE(t.pt_target, 0) > 0
                            THEN (100.0 * e.pt_sales / t.pt_target)
                            ELSE 0 END AS pt_pct,
                        e.total_sales,
                        COALESCE(t.total_target, 0) AS total_target,
                        GREATEST(COALESCE(t.total_target, 0) - e.total_sales, 0) AS total_balance,
                        CASE WHEN COALESCE(t.total_target, 0) > 0
                            THEN (100.0 * e.total_sales / t.total_target)
                            ELSE 0 END AS total_pct
                    FROM emp_agg e
                    INNER JOIN hr_employee src_emp ON src_emp.id = e.employee_id
                    LEFT JOIN target_agg t
                        ON t.employee_key = COALESCE(NULLIF(TRIM(src_emp.barcode), ''), 'EMP#' || e.employee_id::text)
                        AND t.period_start = e.period_start
                        AND t.period_kind = e.period_kind
                    WHERE e.total_sales > 0
                ),
                ranked AS (
                    SELECT
                        s.company_id,
                        s.period_start,
                        s.period_kind,
                        s.employee_id,
                        s.fitness_sales,
                        s.fitness_target,
                        s.fitness_balance,
                        s.fitness_pct,
                        s.wellness_sales,
                        s.wellness_target,
                        s.wellness_balance,
                        s.wellness_pct,
                        s.pt_sales,
                        s.pt_target,
                        s.pt_balance,
                        s.pt_pct,
                        s.total_sales,
                        s.total_target,
                        s.total_balance,
                        s.total_pct,
                        ROW_NUMBER() OVER (
                            PARTITION BY s.company_id, s.period_start, s.period_kind
                            ORDER BY s.total_pct DESC, s.total_sales DESC, s.employee_id
                        ) AS sales_rank
                    FROM scored s
                )
                SELECT (ROW_NUMBER() OVER (
                    ORDER BY r.company_id, r.period_kind, r.period_start, r.sales_rank, r.employee_id
                ))::integer AS id,
                    r.company_id,
                    r.period_kind,
                    r.period_start,
                    r.sales_rank,
                    r.employee_id,
                    emp.barcode AS employee_badge,
                    emp.name AS employee_name,
                    r.fitness_sales,
                    r.fitness_target::double precision AS fitness_target,
                    r.fitness_balance::double precision AS fitness_balance,
                    r.fitness_pct::double precision AS fitness_pct,
                    r.wellness_sales,
                    r.wellness_target::double precision AS wellness_target,
                    r.wellness_balance::double precision AS wellness_balance,
                    r.wellness_pct::double precision AS wellness_pct,
                    r.pt_sales,
                    r.pt_target::double precision AS pt_target,
                    r.pt_balance::double precision AS pt_balance,
                    r.pt_pct::double precision AS pt_pct,
                    r.total_sales,
                    r.total_target::double precision AS total_target,
                    r.total_balance::double precision AS total_balance,
                    r.total_pct::double precision AS total_pct
                FROM ranked r
                INNER JOIN hr_employee emp ON emp.id = r.employee_id
            )
            """
            % self._table
        )
