from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import base64
import logging

_logger = logging.getLogger(__name__)


class WizTherapyForm(models.TransientModel):
    _name = 'wiz.therapy.form'
    _description = 'Therapy Form'

    therapy_id = fields.Many2one('therapy.order', 'Therapy Order', required=True)
    partner_id = fields.Many2one('res.partner', 'Member', related='therapy_id.partner_id', readonly=True)
    signature = fields.Binary('Signature', required=True)
    line_ids = fields.One2many(related='therapy_id.deduction_line_ids', string='Deduction Line')

    def action_print(self):
        customer_form_report = self.env['ir.actions.report']._get_report_from_name('am_wellness.report_therapy_order_receipt')
        res_bin, report_type = customer_form_report._render_qweb_pdf(customer_form_report,[self.id])
        res = base64.b64encode(res_bin)
        name = f"{self.therapy_id.partner_id.membership}.pdf"
        self.therapy_id.write({'signed_form': res,
                               'filename': name})

        attachment = self.env['ir.attachment'].create({
            'name': name,
            'type': 'binary',
            'datas': res,
            'res_model': 'therapy.order',
            'res_id': self.therapy_id.id,
            'mimetype': 'application/pdf',
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }




