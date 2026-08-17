from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil import relativedelta
import logging

_logger = logging.getLogger(__name__)


BR_ACHIEVED_MIN_PERCENT = 85


class ReportCommission(models.Model):
    _name = 'commission.report'
    _description = 'Commission Report'

    name = fields.Char(string='Name')
    company_id = fields.Many2one('res.company', string='Company', required=True)
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    commission_ids = fields.One2many(
        'employee.commission', 'report_id', string='Commissions')

    branch_achievement = fields.Text(string='Branch Achievement', help="Achievement details of the branch for the commission period in JSON format.")

    def compute_branch_achievement(self):
        """Compute branch achievement for the commission report."""
        self.ensure_one()

        # Verification of date range
        if not self.date_from or not self.date_to:
            raise UserError("Please set the date range for the commission report.")

        period_start_date = self.date_from.strftime('%Y-%m-%d')[-2:]
        if period_start_date != '01':
            raise UserError("The date range must start from the first day of the month.")

        end_month_date = self.date_from + relativedelta.relativedelta(months=1, days=-1)
        if end_month_date != self.date_to:
            raise UserError("The date range must end on the last day of the month.")

        # Computation of branch achievement
        branch_achievement = self.env['branch.target'].get_achievement(
            self.company_id.id, self.date_from.year, self.date_from.strftime('%m'))
        self.branch_achievement = str(branch_achievement)

    @api.model
    def get_employee(self, company):
        """Fetch employees for the given company.
        returns: [(employee_id.id, employee.name)]
        """
        if not company:
            return []

        employee_ids = self.env['hr.employee'].search([('company_id', '=', company)])
        res = [(employee.id, employee.name) for employee in employee_ids]
        return res

    def button_compute_commission(self):
        """Compute commission for all employees in the report."""
        self.ensure_one()

        if not self.date_from or not self.date_to:
            raise UserError("Please set the date range for the commission report.")

        self.compute_branch_achievement()

        employee_ids = self.env['hr.employee'].search([
            ('company_id', '=', self.company_id.id),
            '|', '|',
            ('job_id.is_consultant', '=', True),
            ('job_id.is_therapist', '=', True),
            ('job_id.is_body_therapist', '=', True)])

        self.commission_ids = [(5, 0, 0), *[(0, 0, {'employee_id': emp.id}) for emp in employee_ids]]
        for commission in self.commission_ids:
            commission.compute_employee_commission()

    def button_excel_commission(self):
        return {
            'type': 'ir.actions.act_url',
            'url': '/commission_report/download_xlsx?id=%s' % self.id,
            'target': 'self',
        }


class EmployeeCommission(models.Model):
    _name = 'employee.commission'
    _description = 'Employee Commission'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    job_id = fields.Many2one(related='employee_id.job_id', string='Job Title', store=True, readonly=True)
    commission_amount = fields.Float(string='Commission Amount')
    note = fields.Text(string='Note')
    report_id = fields.Many2one('commission.report', string='Commission Report', ondelete='cascade')
    calculation_detail = fields.Text('Calculation details (json)', help="Details of the commission calculation in JSON format.")

    def compute_employee_commission(self):
        self.ensure_one()
        msg = ""
        commission = 0

        if self.employee_id.job_id.is_consultant:
            year = self.report_id.date_from.year
            domain = [('year', '=', year), ('employee_id', '=', self.employee_id.id),
                      ('company_id', '=', self.report_id.company_id.id)]
            target_id = self.env['employee.target'].search(domain, limit=1)
            if not target_id:
                raise UserError("No target found for the employee %s in the specified year." % self.employee_id.name)

            month = self.report_id.date_from.strftime('%m')
            target_line_ids = self.env['employee.target.line'].search([
                ('target_id', '=', target_id.id),
                ('month', '=', month),
            ])
            commission, msg, commission_details = self._compute_consultant_commission(target_line_ids, year, month, msg, commission)

        else: # Therapist / Body Therapist
            commission, msg, commission_details = self.compute_therapist_commission()

        msg += "\n\n" + f"Total Commission: {commission} ------"
        self.commission_amount = commission
        self.note = msg
        self.calculation_detail = str(commission_details)


    def compute_therapist_commission(self):
        """Compute commission for therapists and body therapists."""
        self.ensure_one()
        msg = ""
        commission_details = {}
        package_usage_ids = self.env['package.usage'].search([
            ('employee_id', '=', self.employee_id.id),
            ('deduction_date', '>=', self.report_id.date_from),
            ('deduction_date', '<=', self.report_id.date_to)
        ])

        total_lst = package_usage_ids and package_usage_ids.mapped(lambda r: r.qty * r.product_activity_id.service_commission_1) or []
        range_service_provided = total_lst and sum(total_lst) or 0.0

        # Base amount - amount earned from services provided
        commission = range_service_provided

        # Addition commission on the amount earned from services provided
        # if the amount is above the minimum range set in the configuration
        # and if the branch sales target on package is achieved.
        range_minimum_map = {'spa': 'am_sale_commission.range_service_spa',
                             'body': 'am_sale_commission.range_service_body'}
        code = self.employee_id.job_id.is_body_therapist and 'body' or 'spa'
        range_code = range_minimum_map.get(code, 'am_sale_commission.range_service_body')
        range_minimum = float(self.env['ir.config_parameter'].sudo().get_param(range_code, default='1000'))

        branch_achievement = self.report_id.branch_achievement and eval(self.report_id.branch_achievement) or {}
        package_data = branch_achievement.get('wellness_package', (0, 0))
        package_sale_achieved = package_data[1] > package_data[0]

        additional_commission = 0.0
        commission_rate = 0.0
        if range_service_provided >= range_minimum:
            commission_rate = float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.range_base_commission', '0'))
            if package_sale_achieved:
                commission_rate += float(self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.range_additional_commission', '0'))
            additional_commission = (commission_rate * range_service_provided) / 100

        commission += additional_commission

        summary = self.env['staff.commission.line'].get_attributed_sale(self.report_id.date_from,
                                                                        self.report_id.date_to, self.employee_id)

        # Referral commission - Commission earned on the sales of spa packages
        total_package_referred = summary.get('wellness_package', 0.0)
        commission_rate = self.env['commission.config'].get_therapist_commission_from_range(total_package_referred)
        referral_commission = (total_package_referred * commission_rate) / 100
        commission += referral_commission

        # Product Sales Commission - Commission earned from attributed product sales
        branch_achievement_wellness_product = branch_achievement.get('wellness_product', (0, 0))
        achieved = branch_achievement_wellness_product[1] > branch_achievement_wellness_product[0]
        base_product_commission_id = self.env['commission.config'].search([('name', '=', 'am_sale_commission.base_product_commission')], limit=1)
        if not base_product_commission_id:
            raise UserError("Base product commission configuration not found.")
        product_commission_rate = base_product_commission_id.value_percent

        if achieved:
            additional_product_commission_id = self.env['commission.config'].search([('name', '=', 'am_sale_commission.additional_product_commission')], limit=1)
            if not additional_product_commission_id:
                raise UserError("Additional product commission configuration not found.")
            product_commission_rate += additional_product_commission_id.value_percent
        total_wellness_product = summary.get('wellness_product', 0.0)
        product_commission = (total_wellness_product * product_commission_rate) / 100
        commission += product_commission

        commission_details['Total Number of Services'] = len(package_usage_ids)
        commission_details['Range'] = range_service_provided
        commission_details['Package Referred'] = total_package_referred
        commission_details['Referral Commission'] = referral_commission
        commission_details['Product Sales'] = total_wellness_product
        commission_details['Product Commission'] = product_commission
        commission_details['Commission'] = commission

        return commission, msg, commission_details

    def _compute_consultant_commission(self, target_line_ids, year, month, msg, commission):
        """Implement the commission calculation logic for consultants, wellness and fitness"""

        # initialize variables
        commission_details = {}

        # initialize commission parameters
        base_commission = float(
            self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.base', default='0'))
        achieved_commission = float(
            self.env['ir.config_parameter'].sudo().get_param('am_sale_commission.achieved', default='0'))

        branch_target_id = self.env['branch.target'].search(
            [('year', '=', year), ('company_id', '=', self.report_id.company_id.id)], limit=1)

        # Branch Wellness Achievement Calculation >>> To simplify, because the branch wellness achievement is calculated
        # in the report.
        br_wellness_package_target_id = branch_target_id.wellness_package_target_ids.filtered(
            lambda l: l.month == month)
        br_wellness_product_target_id = branch_target_id.wellness_product_target_ids.filtered(
            lambda l: l.month == month)

        br_wellness_package_achieved = br_wellness_package_target_id and br_wellness_package_target_id.achieved_value or 0.0
        br_wellness_package_target = br_wellness_package_target_id and br_wellness_package_target_id.target_value or 0.0
        br_wellness_package_achieve_percent = br_wellness_package_target and (
                    br_wellness_package_achieved / br_wellness_package_target) * 100 or 0

        br_wellness_product_achieved = br_wellness_product_target_id and br_wellness_product_target_id.achieved_value or 0.0
        br_wellness_product_target = br_wellness_product_target_id and br_wellness_product_target_id.target_value or 0.0
        br_wellness_product_achieve_percent = br_wellness_product_target and (
                    br_wellness_product_achieved / br_wellness_product_target) * 100 or 0

        commission_details['Br. Well. Pack. Achiev. %'] = br_wellness_product_achieve_percent
        commission_details['Br. Well. Prd. Achiev. %'] = br_wellness_product_achieve_percent

        # Branch Fitness Achievement Calculation
        br_fitness_package_target_id = branch_target_id.fitness_package_target_ids.filtered(lambda l: l.month == month)
        br_fitness_package_achieved = br_fitness_package_target_id and br_fitness_package_target_id.achieved_value or 0.0
        br_fitness_package_target = br_fitness_package_target_id and br_fitness_package_target_id.target_value or 0.0
        br_fitness_package_achieve_percent = br_fitness_package_target and (
                    br_fitness_package_achieved / br_fitness_package_target) * 100 or 0

        commission_details['Br. Fit. Pack. Achiev. %'] = br_fitness_package_achieve_percent

        achieved_map = {'wellness_package': br_wellness_package_achieved,
                        'fitness_package': br_fitness_package_achieved}

        json_label_map = {'wellness_package': 'Well. Pack.',
                          'fitness_package': 'Fit. Pack.'}

        for line in target_line_ids.filtered(lambda l: l.sale_type in ['wellness_package', 'fitness_package']):

            label = json_label_map.get(line.sale_type, line.sale_type)
            commission_details[label + ' Target'] = line.target_value
            commission_details[label + ' Achieved'] = line.achieved_value

            br_package_achieved = achieved_map.get(line.sale_type, 0.0)

            # Commission for sales of packages
            msg += f"\n\nProcessing {line.sale_type} sales -----\n"
            if line.target_value > line.achieved_value:
                commission_rate = base_commission
                msg += f"{line.sale_type} : Target {line.target_value} : Achieved {line.achieved_value}: Base rate applied. ({base_commission}%)"

            else:
                commission_rate = achieved_commission
                msg += f"{line.sale_type} : Target {line.target_value} : Achieved {line.achieved_value}: Achieved rate applied. ({achieved_commission}%)"

                if BR_ACHIEVED_MIN_PERCENT <= br_package_achieved < 100:
                    commission_rate += 0.5
                    msg += "\n" + f"Branch Package Achievement between {BR_ACHIEVED_MIN_PERCENT}% and 100%: Additional 0.5% commission rate applied."
                elif br_package_achieved >= 100:
                    commission_rate += 2
                    msg += "\n" + f"Branch Package Achievement >= 100%: Additional 2% commission rate applied."

            # Top up commission for Wellness Product Sales only
            if line.sale_type == 'wellness_package':
                if br_wellness_product_achieve_percent >= 100:
                    commission_rate += 0.5
                    msg += "\n" + f"Branch Wellness Product Achievement >= 100%: Additional 1% commission rate applied."
                    this_commission = (line.achieved_value * commission_rate) / 100
                    commission += (line.achieved_value * commission_rate) / 100
                    msg += "\n" + f"Commission for {line.sale_type}: {line.achieved_value} * {commission_rate}% = {this_commission}"

                else:
                    commission += (line.achieved_value * commission_rate) / 100
                    this_commission = (line.achieved_value * commission_rate) / 100
                    msg += "\n" + f"Commission for {line.sale_type}: {line.achieved_value} * {commission_rate}% = {this_commission}"

                    shared_commission_total = 0.02 * br_wellness_product_achieved
                    shared_commission = shared_commission_total / len(target_line_ids)
                    msg += "\n" + f"Branch Wellness Product Achievement < 100%: 2% Commission ({shared_commission_total} or {shared_commission}/Consultant)"
                    commission += shared_commission

            else:  # Fitness Package Sales
                commission += (line.achieved_value * commission_rate) / 100
                this_commission = (line.achieved_value * commission_rate) / 100
                msg += "\n" + f"Commission for {line.sale_type}: {line.achieved_value} * {commission_rate}% = {this_commission}"

        return commission,  msg, commission_details