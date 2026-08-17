from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
from dateutil.relativedelta import relativedelta
import logging

_logger = logging.getLogger(__name__)


class PackageExtension(models.Model):
    _name = 'package.extension'
    _description = 'Package Extension'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'id'

    division = fields.Selection([('wellness', 'Wellness'),
                                 ('fitness', 'Fitness'),
                                 ('pt', 'Personal Training')], string='Division', default='fitness', required=True, tracking=True)

    partner_id = fields.Many2one('res.partner', string='Member', tracking=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        store=True,
        readonly=False,
        index=True,
        default=lambda self: self.env.company,
    )

    package_type = fields.Selection([('service', 'Service Package'),
                                     ('credit', 'Credit Package')], 'Package type', default='service',
                                    required=True, tracking=True)

    service_package_id = fields.Many2one('service.package', 'Service Package', ondelete='restrict', tracking=True, copy=False)
    credit_package_id = fields.Many2one('credit.package', 'Credit Package', ondelete='restrict', tracking=True, copy=False)

    # Helper fields to compute the number of days to extend
    missed_period_date_start = fields.Date('Missed Period Start Date')
    missed_period_date_end = fields.Date('Missed Period End Date')
    missed_days_to_extend = fields.Integer('Missed Days to Extend', compute='_compute_missed_days_to_extend')

    @api.onchange('division')
    def _onchange_division(self):
        '''
        On change of division, reset the package fields.
        '''
        self.service_package_id = False
        self.credit_package_id = False
        self.package_type = 'service'

    @api.depends('missed_period_date_start', 'missed_period_date_end')
    def _compute_missed_days_to_extend(self):
        '''
        Computes the number of days between missed_period_date_start and missed_period_date_end.
        '''
        for extension in self:
            if extension.missed_period_date_start and extension.missed_period_date_end:
                delta = extension.missed_period_date_end - extension.missed_period_date_start
                extension.missed_days_to_extend = delta.days + 1  # Inclusive of both start and end dates
            else:
                extension.missed_days_to_extend = 0

    # Related field to display the package product
    package_product_id = fields.Many2one('product.product', string='Package Product', compute="_compute_package_product")

    def _compute_package_product(self):
        '''
        Computes the resulting product by combining the service package and the credit package.

        Priority is given to the service package. If it's not available, the credit package is used.
        '''
        for extension in self:
            service_product_id = extension.service_package_id.product_id.id if extension.service_package_id else None
            credit_product_id = extension.credit_package_id.product_id.id if extension.credit_package_id else None

            extension.package_product_id = service_product_id or credit_product_id

    # New fields for enhanced extension functionality
    extension_type = fields.Selection([
        ('mobile_request', 'Member Request (Mobile App)'),
        ('manual', 'Manual Extension'),
        ('booking_cancel', 'Booking Cancellation with Extension')
    ], string='Extension Type', required=True, tracking=True, default='manual')
    
    supporting_documents = fields.Binary('Supporting Documents')
    document_filename = fields.Char('Document Filename')
    duration_unit = fields.Selection([('day', 'Days'), ('month', 'Months')], default='day', tracking=True)
    
    # Original fields
    state = fields.Selection([('new', 'New'),
                              ('approved', 'Approved'),
                              ('rejected', 'Rejected'),
                              ('cancelled', 'Cancelled')], string='Status', default='new', required=True, tracking=True)
    reason = fields.Text(string='Reason', tracking=True)
    duration = fields.Integer('Duration', tracking=True)
    request_date = fields.Date('Request Date', default=lambda self: fields.Date.context_today(self))
    date = fields.Date('Date', help='Approval/Reject date', tracking=True)
    user_id = fields.Many2one('res.users', 'Approved/Rejected by', tracking=True)
    note = fields.Text('Note')

    @api.constrains('service_package_id')
    def _check_service_package_extendable(self):
        for record in self:
            package = record.service_package_id
            if package and package.product_id.is_trial:
                raise ValidationError('Trial packages cannot be extended.')

    def _action_open_reject_reason_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Reject Package Extension",
            "res_model": "package.extension.reject.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "package.extension",
                "active_ids": self.ids,
            },
        }

    def button_approve(self):
        """Complete the approval logic that actually extends the package, in the module am_fitness"""

        self.ensure_one()
        record = self
        # Update extension record
        record.write({
            'state': 'approved',
            'date': fields.Date.today(),
            'user_id': self.env.user.id
        })

        # Post message
        record.message_post(
            body=f"Package extension approved",
            message_type='notification'
        )

    def button_reject(self):
        reject_note = (self.env.context.get("package_extension_reject_note") or "").strip()
        if not reject_note:
            return self._action_open_reject_reason_wizard()

        for record in self:
            record.write(
                {
                    "state": "rejected",
                    "date": fields.Date.today(),
                    "user_id": self.env.user.id,
                    "note": reject_note,
                }
            )
            record.message_post(body="Package extension request rejected.", message_type="notification")
        return True

    def button_reset(self):
        self.write({'state': 'new'})

    def button_cancel(self):
        """
        Cancel the package extension request
        Attempt to revert any changes if already approved
        """
        self.ensure_one()
        self.write({'state': 'cancelled'})
        # if self.service_package_id:



    @api.model
    def create_mobile_request(self, partner_id, package_id, package_type, duration, duration_unit, reason, documents=None):
        """API method for mobile app extension requests"""
        vals = {
            'partner_id': partner_id,
            'package_type': package_type,
            'extension_type': 'mobile_request',
            'duration': duration,
            'duration_unit': duration_unit,
            'reason': reason,
            'state': 'new'
        }
        
        if package_type == 'service':
            vals['service_package_id'] = package_id
        else:
            vals['credit_package_id'] = package_id
            
        if documents:
            vals['supporting_documents'] = documents
            vals['document_filename'] = 'supporting_document.pdf'
            
        return self.create(vals)


class CreditPackageExtension(models.Model):
    _name = 'credit.package.extension'
    _description = 'Credit Package Extension history'

    credit_package_id = fields.Many2one('credit.package', 'Credit Package', ondelete='cascade')
    extension_date = fields.Date('Extension Date')
    old_date = fields.Date('Old Expiry Date')
    new_date = fields.Date('New Expiry Date')
    days = fields.Integer('Days', compute='_compute_days', store=True)
    reason = fields.Text('Reason')

    @api.depends('old_date', 'new_date')
    def _compute_days(self):
        for record in self:
            record.days = (
                (record.new_date - record.old_date).days
                if record.old_date and record.new_date
                else 0
            )


class ServicePackageExtension(models.Model):
    _name = 'service.package.extension'
    _description = 'Service Package Extension history'

    service_package_id = fields.Many2one('service.package', 'Service Package', ondelete='cascade')
    extension_date = fields.Date('Extension Date')
    old_date = fields.Date('Old Expiry Date')
    new_date = fields.Date('New Expiry Date')
    days = fields.Integer('Days', compute='_compute_days', store=True)
    reason = fields.Text('Reason')

    @api.depends('old_date', 'new_date')
    def _compute_days(self):
        for record in self:
            record.days = (
                (record.new_date - record.old_date).days
                if record.old_date and record.new_date
                else 0
            )
