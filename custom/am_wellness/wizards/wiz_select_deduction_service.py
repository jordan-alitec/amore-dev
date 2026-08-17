from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)

# Is this still used ? to check - i think this can be removed

class WizSelectDeductionService(models.TransientModel):
    _name = 'wiz.select.deduction.service'
    _description = 'Wizard to select deduction service'

    deduction_id = fields.Many2one('therapy.deduction.line', string='Deduction')
    is_credit_package = fields.Boolean(string='Is Credit Package')
    line_ids = fields.One2many('wiz.select.deduction.service.line', 'wiz_id', string='Services')
    keyword_search = fields.Char(string='Search')
    selected_service_ids = fields.Many2many('product.activity', string='Selected Service')

    def button_filter(self):
        allowed_ids = self.deduction_id._get_allowed_service(keyword=self.keyword_search)
        line = [(5, 0, 0)]
        for service in allowed_ids:
            line.append((0, 0, {'service_id': service.id}))
        self.line_ids = line
        action = {
            'type': 'ir.actions.act_window',
            'name': 'Select Service',
            'view_mode': 'form',
            'res_model': 'wiz.select.deduction.service',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': self.id,
        }
        return action

    def action_select(self):
        """
        if the deduction is a for a credit package, we allow to select multiple services, and therefore to create
        multiple deduction for the same package
        """
        self.ensure_one()
        if not self.selected_service_ids:
            return

        self.deduction_id.write({'product_activity_id': self.selected_service_ids[0].id,
                                 'activity_description': f'[{self.selected_service_ids[0].code}] {self.selected_service_ids[0].name}',
                                 'qty': 1,})

        if len(self.selected_service_ids) > 1:
            res = []
            for service in self.selected_service_ids[1:]:
                base_vals = self._prepare_deduction_line_vals()
                base_vals.update({
                    'product_activity_id': service.id,
                    'activity_description': f'[{service.code}] {service.name}',
                    'qty': 1,
                })
                res.append((0, 0, base_vals))
            self.deduction_id.order_id.write({'deduction_line_ids': res})

        return

    def _prepare_deduction_line_vals(self):
        if self.deduction_id.type != 'credit':
            raise UserError('This method is only for credit deduction')

        deduction_id = self.deduction_id
        field_name = ['sequence', 'package_number', 'type', 'purchase_date', 'expiry_date', 'remaining', 'free_credit']
        vals = [(field, deduction_id[field]) for field in field_name]

        m2o_list = ['order_id', 'combo_package_id', 'credit_package_id', 'product_id']
        for field in m2o_list:
            if deduction_id[field]:
                vals.append((field, deduction_id[field].id))

        vals = dict(vals)
        return vals


class WizSelectDeductionServiceLine(models.TransientModel):
    _name = 'wiz.select.deduction.service.line'
    _description = 'Wizard to select deduction service line'

    wiz_id = fields.Many2one('wiz.select.deduction.service', string='Wizard', ondelete='cascade')
    service_id = fields.Many2one('product.activity', string='Service')

    def button_select(self):
        self.ensure_one()
        if not self.wiz_id.is_credit_package:
            self.wiz_id.deduction_id.write({'product_activity_id': self.service_id.id,
                                            'activity_description': f'[{self.service_id.code}] {self.service_id.name}',
                                            'qty': 1,})
        else:
            self.wiz_id.selected_service_ids += self.service_id
            action = {
                'type': 'ir.actions.act_window',
                'name': 'Select Service',
                'view_mode': 'form',
                'res_model': 'wiz.select.deduction.service',
                'views': [(False, 'form')],
                'target': 'new',
                'res_id': self.wiz_id.id,
            }
            return action