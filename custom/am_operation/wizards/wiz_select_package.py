from odoo import api, fields, models, _
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


# class WizBookingLineAssign(models.TransientModel):
#     _name = 'wiz.booking.line.assign'
#     _description = 'Wiz Booking Line Assign'

    # booking_line_id = fields.Many2one('service.booking.line', 'Booking')
    # activity_id = fields.Many2one('product.activity', 'Service')
    # service_package_id = fields.Many2one('service.package', 'Service Package Selected')
    # credit_package_id = fields.Many2one('credit.package', 'Credit Package Selected')
    # top_up = fields.Boolean('Top up needed')
    # top_up_amount = fields.Float('Top Up Amount')
    #     amount = fields.Float('Qty / Amount', compute='compute_charge_amount')
    #     uom = fields.Char('Uom', compute='compute_charge_amount')
    #     charge_selection = fields.Selection([('service', 'Service Package'),
    #                                          ('credit', 'Credit / Top up'),
    #                                          ('session', 'New')], string='Charge type', compute='compute_charge_amount')
    #
    #     single_session = fields.Boolean('Single Session', compute='update_values', store=True)
    #     service_package_ids = fields.One2many('wiz.select.service.package', 'wiz_id', 'Service Packages')
    #     credit_package_ids = fields.One2many('wiz.select.credit.package', 'wiz_id', 'Credit Packages')
    #     count_selected = fields.Integer('Selected Count', compute='_compute_count_selected')
    #
    #     def action_confirm(self):
    #         if self.single_session or self.count_selected == 1:
    #             if self.credit_package_id:
    #                 charge_name = self.credit_package_id.name
    #             elif self.service_package_id:
    #                 charge_name = self.service_package_id.name
    #             elif self.single_session:
    #                 charge_name = 'POS'
    #             else:
    #                 charge_name = False
    #
    #             vals = {
    #                 'uom': self.uom,
    #                 'amount': self.amount,
    #                 'charge_selection': self.charge_selection,
    #                 'credit_package_id': self.credit_package_id and self.credit_package_id.id or False,
    #                 'service_package_id': self.service_package_id and self.service_package_id.id or False,
    #                 'top_up': self.top_up,
    #                 'top_up_amount': self.top_up_amount,
    #                 'charge_name': charge_name
    #             }
    #
    #             self.booking_line_id.write(vals)
    #         else:
    #             raise UserError(_('Unable to confirm this assigment'))
    #
    #         return
    #
    #     @api.depends('service_package_ids.selected', 'credit_package_ids.selected')
    #     def _compute_count_selected(self):
    #         for rec in self:
    #             service_count = len(rec.service_package_ids.filtered(lambda r: r.selected))
    #             credit_count = len(rec.credit_package_ids.filtered(lambda r: r.selected))
    #             rec.count_selected = service_count + credit_count
    #             if rec.count_selected > 0:
    #                 rec.single_session = False
    #
    #     @api.depends('count_selected')
    #     def update_values(self):
    #         for rec in self:
    #             if rec.count_selected > 0:
    #                 rec.single_session = False
    #
    #             if rec.count_selected > 1:
    #                 rec.amount = 0
    #                 rec.credit_package_id = False
    #                 rec.service_package_id = False
    #
    #             if rec.count_selected == 1:
    #                 credit_line_id = rec.credit_package_ids.filtered(lambda r: r.selected)
    #                 service_line_id = rec.service_package_ids.filtered(lambda r: r.selected)
    #                 rec.credit_package_id = credit_line_id and credit_line_id[0].credit_package_id or False
    #                 rec.service_package_id = service_line_id and service_line_id[0].service_package_id or False
    #
    #     @api.depends('single_session', 'credit_package_id', 'service_package_id', 'count_selected')
    #     def compute_charge_amount(self):
    #         for rec in self:
    #             if rec.single_session:
    #                 rec.charge_selection = 'session'
    #                 rec.amount = rec.activity_id.get_default_price()
    #                 rec.uom = "S$"
    #                 rec.service_package_id = False
    #                 rec.credit_package_id = False
    #                 for line in rec.service_package_ids:
    #                     line.selected = False
    #                 for line in rec.credit_package_ids:
    #                     line.selected = False
    #                 continue
    #
    #             if rec.count_selected != 1:
    #                 rec.charge_selection = False
    #                 rec.amount = 0
    #                 rec.uom = False
    #
    #             else:
    #                 if rec.service_package_id:
    #                     rec.charge_selection = 'service'
    #                     rec.uom = 'Unit'
    #                     rec.amount = 1
    #                 else:
    #                     rec.charge_selection = 'credit'
    #                     rec.uom = 'S$'
    #                     discounted_price = rec.booking_line_id.get_discounted_package_price(rec.credit_package_id)
    #                     rec.amount = discounted_price
    #
    #
    # class WizSelectPackageService(models.TransientModel):
    #     _name = 'wiz.select.service.package'
    #     _description = 'Wiz Select Service Package'
    #
    #     wiz_id = fields.Many2one('wiz.booking.line.assign', 'Package Selection')
    #     service_package_id = fields.Many2one('service.package', 'Service Package')
    #     selected = fields.Boolean('Selected')
    #     remaining_qty = fields.Integer('Remaining Quantity')
    #
    #
    # class WizSelectPackageCredit(models.TransientModel):
    #     _name = 'wiz.select.credit.package'
    #     _description = 'Wiz Select Credit Package'
    #
    #     wiz_id = fields.Many2one('wiz.booking.line.assign', 'Package Selection')
    #     credit_package_id = fields.Many2one('credit.package', 'Credit Package')
    #     selected = fields.Boolean('Selected')
    #     remaining_amount = fields.Float('Remaining Amount')
