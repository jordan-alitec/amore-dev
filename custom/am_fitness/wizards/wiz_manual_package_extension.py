from datetime import timedelta

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class WizManualPackageExtension(models.TransientModel):
    _name = 'wiz.manual.package.extension'
    _description = 'Wizard for Manual Package Extension'

    partner_id = fields.Many2one('res.partner', 'Member', required=True)
    package_type = fields.Selection([('service', 'Service Package'), ('credit', 'Credit Package')],
                                    default='service', required=True)
    service_package_id = fields.Many2one('service.package', 'Service Package',
                                         domain="[('partner_id', '=', partner_id), ('division', '=', 'fitness'), ('product_id.is_trial', '=', False)]")
    credit_package_id = fields.Many2one('credit.package', 'Credit Package',
                                        domain="[('partner_id', '=', partner_id)]")
    duration = fields.Integer('Extension Duration', required=True, default=1)
    duration_unit = fields.Selection([('day', 'Days'), ('month', 'Months')], default='day', required=True)
    reason = fields.Text('Reason', required=False)
    note = fields.Text('Note')
    supporting_documents = fields.Binary('Supporting Documents', help='Upload supporting documents (optional)')
    document_filename = fields.Char('Document Filename', readonly=True)

    @api.onchange('package_type')
    def _onchange_package_type(self):
        self.service_package_id = False
        self.credit_package_id = False

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        self.service_package_id = False
        self.credit_package_id = False

    @api.onchange('supporting_documents')
    def _onchange_supporting_documents(self):
        if self.supporting_documents:
            self.document_filename = self.env.context.get('filename') or 'supporting_document.pdf'
        else:
            self.document_filename = False

    def action_extend_package(self):
        self.ensure_one()
        if not self.env.user.has_group('am_view_access.cap_package_extension_manage'):
            raise AccessError(self.env._('You do not have access to manual package extensions.'))
        if self.duration <= 0:
            raise ValidationError('Duration must be greater than 0.')

        if self.package_type == 'service':
            pkg = self.service_package_id
            if not pkg:
                raise ValidationError('Please select a service package.')
            if pkg.product_id.is_trial:
                raise ValidationError('Trial packages cannot be extended.')
            old_date = pkg.extended_date
            if not old_date:
                raise ValidationError('The selected package has no expiry date to extend from.')
            if self.duration_unit == 'day':
                new_date = old_date + timedelta(days=self.duration)
            else:
                new_date = old_date + relativedelta(months=self.duration)
            days = (new_date - old_date).days
            note = (
                f'Manual extension period: {old_date} to {new_date}. '
                f'Package extended by {days} day(s). '
                f'Reason: {self.reason or "-"}'
            )
            pkg.extend_package(new_date, note=note)
        else:
            pkg = self.credit_package_id
            if not pkg:
                raise ValidationError('Please select a credit package.')
            old_date = pkg.compute_expiry_date()
            if not old_date:
                raise ValidationError('The selected package has no expiry date to extend from.')
            if self.duration_unit == 'day':
                new_date = old_date + timedelta(days=self.duration)
            else:
                new_date = old_date + relativedelta(months=self.duration)
            pkg.extend_package(new_date, reason=self.reason or '')

        self.env['package.extension'].create({
            'partner_id': self.partner_id.id,
            'package_type': self.package_type,
            'service_package_id': self.service_package_id.id if self.package_type == 'service' else False,
            'credit_package_id': self.credit_package_id.id if self.package_type == 'credit' else False,
            'extension_type': 'manual',
            'duration': self.duration,
            'duration_unit': self.duration_unit,
            'reason': self.reason,
            'note': self.note,
            'supporting_documents': self.supporting_documents,
            'document_filename': self.document_filename,
            'state': 'approved',
            'date': fields.Date.today(),
            'user_id': self.env.user.id,
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Success',
                'message': f"Package extended by {self.duration} {self.duration_unit}(s).",
                'type': 'success',
                'sticky': False,
            }
        }
