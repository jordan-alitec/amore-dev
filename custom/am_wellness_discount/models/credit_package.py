from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from datetime import datetime, timedelta
import time
import logging

_logger = logging.getLogger(__name__)


class CreditPackage(models.Model):
    _inherit = 'credit.package'

    def _new_anniversary_promo_allowed(self):
        """
        For the current package, return a list of the categories allowed for the anniversary promo at the current date
        """
        self.ensure_one()

        # Get the current date
        today = fields.Date.context_today(self)
        res = []

        # get the anniversary period

        python_time_start = time.time()

        begin_date = self.start_date or self.purchase_date or False
        if not begin_date:
            return res

        begin_year = begin_date.year
        begin_month = begin_date.month
        begin_day = begin_date.day
        if begin_year == today.year:
            period_end = datetime(today.year + 1, begin_month, begin_day) - timedelta(days=1)
        else:
            period_1_end = datetime(today.year, begin_month, begin_day) - timedelta(days=1)
            period_2_end = datetime(today.year + 1, begin_month, begin_day) - timedelta(days=1)
            period_end = period_1_end if datetime.now() < period_2_end else period_2_end
        period_start = datetime(period_end.year - 1, period_end.month, period_end.day) + timedelta(days=1)

        period_start = period_start.date()
        period_end = period_end.date()

        python_time_end = time.time()
        _logger.info(f"promo {self.id} python date calculation executed in {python_time_end - python_time_start} seconds")

        # Python version: loop through all categories
        # get the list of categories

        # test1_time_start = time.time()
        # category_ids = self.env['year.benefit.category'].search([(1, '=', 1)])
        # for categ_id in category_ids:
        #
        #     # Search the package usage
        #
        #     domain = [('package_type', '=', 'credit'),
        #               ('credit_package_id', '=', self.id),
        #               ('state', '=', 'used'),
        #               ('deduction_date', '>=', period_start),
        #               ('deduction_date', '<=', period_end),
        #               ('benefit_category_id', '=', categ_id.id)]
        #     ct = self.env['package.usage'].search_count(domain)
        #
        #     # Search the draft therapy order lines
        #     # We automatically assume that draft therapy orders will be used in the current year
        #     deduction_domain = [('order_partner_id', '=', self.partner_id.id),
        #                         ('state', 'not in', ['cancel', 'done']),
        #                         ('credit_package_id', '=', self.id),
        #                         ('use_birthday_discount', '=', True),
        #                         ('benefit_category_id', '=', categ_id.id)]
        #     ct2 = self.env['therapy.deduction.line'].sudo().search_count(deduction_domain)
        #
        #     ct += ct2
        #
        #     total_domain = [('package_type', '=', 'credit'),
        #                     ('credit_package_id', '=', self.id),
        #                     ('state', '=', 'used'),
        #                     ('benefit_category_id', '=', categ_id.id)]
        #     total_ct = self.env['package.usage'].search_count(total_domain)
        #
        #     max_ct = int(self.original_amount / 1000)
        #     if ct == 0 and total_ct < max_ct:
        #         res.append(categ_id.id)
        #
        # test1_time_end = time.time()
        # _logger.info(f"promo {self.id} python check executed in {test1_time_end - test1_time_start} seconds")
        # End Python version --------------------------------------------------

        # SQL optimization: single query for all categories
        test2_time_start = time.time()
        self.env.cr.execute("""
              SELECT ybc.id
              FROM year_benefit_category ybc
              WHERE NOT EXISTS (
                  SELECT 1 FROM package_usage pu 
                  WHERE pu.benefit_category_id = ybc.id 
                  AND pu.credit_package_id = %s 
                  AND pu.state = 'used'
                  AND pu.deduction_date BETWEEN %s AND %s
              )
              AND NOT EXISTS (
                  SELECT 1 FROM therapy_deduction_line tdl
                  WHERE tdl.benefit_category_id = ybc.id
                  AND tdl.credit_package_id = %s
                  AND tdl.use_birthday_discount = true
                  AND tdl.state NOT IN ('cancel', 'done')
              )
              AND (
                  SELECT COUNT(*) FROM package_usage pu2
                  WHERE pu2.benefit_category_id = ybc.id
                  AND pu2.credit_package_id = %s
                  AND pu2.state = 'used'
              ) < %s
          """, (self.id, period_start, period_end, self.id, self.id,
                int(self.original_amount / 1000)))

        sql_res = [row[0] for row in self.env.cr.fetchall()]
        test2_time_end = time.time()
        _logger.info(f"promo {self.id} SQL check executed in {test2_time_end - test2_time_start} seconds")

        # _logger.info(f'sql {sql_res} vs python {res}')

        return sql_res