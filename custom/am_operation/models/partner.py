from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, UserError, ValidationError, AccessError
import logging

_logger = logging.getLogger(__name__)


class Partner(models.Model):
    _inherit = 'res.partner'
    _order = 'create_date desc'

    sequence_code = fields.Char(string="Sequence Code", help='not needed - to remove')
    require_warning = fields.Boolean(string="Require Warning")
    declaration_form_signed = fields.Boolean(string="Declaration Form Signed")
    declaration_remarks = fields.Char(string="Declaration Remarks")
    allow_package_sharing = fields.Boolean(
        string="Allow Package Sharing",
        default=False,
        help="If checked, this partner can be selected in the shared members field of packages"
    )
    shared_partner_ids = fields.Many2many(
        'res.partner',
        'partner_shared_partner_rel',
        'partner_id',
        'shared_partner_id',
        string='Friends & Family',
        domain=[('customer_rank', '>', 0), ('is_company', '=', False)],
        help='Define friends and family members who can be selected when sharing packages. '
             'These partners will appear in the shared members field when creating/editing packages.'
    )

    def write(self, vals):
        """
        Override write to handle removal of partners from shared_partner_ids.
        When a partner is removed from shared_partner_ids, remove them from all packages owned by this partner.
        """
        if 'shared_partner_ids' in vals:
            # Store current shared partners before update
            current_shared_map = {record.id: record.shared_partner_ids for record in self}
            
            # Perform the write
            result = super(Partner, self).write(vals)
            
            # After write, find removed partners and update packages
            for record in self:
                current_shared = current_shared_map.get(record.id, self.env['res.partner'])
                new_shared = record.shared_partner_ids
                removed_partners = current_shared - new_shared
                
                # If partners were removed, update all packages owned by this partner
                if removed_partners:
                    record._remove_partners_from_packages(removed_partners)
        else:
            result = super(Partner, self).write(vals)
        
        return result

    def _remove_partners_from_packages(self, partner_ids):
        """
        Remove partners from all service and credit packages owned by this partner.
        
        Args:
            partner_ids: Recordset of partners to remove from packages
        """
        if not partner_ids or not self.id:
            return
        
        # Find all service packages owned by this partner
        service_packages = self.env['service.package'].search([
            ('partner_id', '=', self.id),
            ('shared_partner_ids', 'in', partner_ids.ids)
        ])
        
        # Remove partners from service packages
        if service_packages:
            for package in service_packages:
                package.shared_partner_ids = package.shared_partner_ids - partner_ids
            _logger.info(
                f"Removed partners {partner_ids.ids} from {len(service_packages)} service packages "
                f"owned by partner {self.id}"
            )
        
        # Find all credit packages owned by this partner
        credit_packages = self.env['credit.package'].search([
            ('partner_id', '=', self.id),
            ('shared_partner_ids', 'in', partner_ids.ids)
        ])
        
        # Remove partners from credit packages
        if credit_packages:
            for package in credit_packages:
                package.shared_partner_ids = package.shared_partner_ids - partner_ids
            _logger.info(
                f"Removed partners {partner_ids.ids} from {len(credit_packages)} credit packages "
                f"owned by partner {self.id}"
            )

    def show_service_package(self):
        self.ensure_one()
        domain = [('partner_id', '=', self.id)]
        record_ids = self.env['service.package'].search(domain)
        action = {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership}',
            'view_mode': 'form',
            'res_model': 'service.package',
            'views': [
                (self.env.ref('am_operation.service_package_view_tree2').id, 'tree'),
                (False, 'form')
            ],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action

    def show_credit_package(self):
        self.ensure_one()
        domain = [('partner_id', '=', self.id)]
        record_ids = self.env['credit.package'].search(domain)
        action = {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership}',
            'view_mode': 'form',
            'res_model': 'credit.package',
            'views': [
                (self.env.ref('am_operation.credit_package_view_tree2').id, 'tree'),
                (False, 'form')
            ],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action

    def show_package_usage(self):
        self.ensure_one()
        domain = [('partner_id', '=', self.id)]
        record_ids = self.env['package.usage'].search(domain)
        action = {
            'type': 'ir.actions.act_window',
            'name': f'{self.membership}',
            'view_mode': 'form',
            'res_model': 'package.usage',
            'views': [
                (self.env.ref('am_operation.package_usage_view_tree2').id, 'tree'),
                (False, 'form')
            ],
            'target': 'current',
            'domain': [('id', 'in', record_ids.ids)],
        }
        return action

    def show_service_booking(self):
        # Temporary - necessary to upgrade the database as this function is called from xml view
        # To be deleted later
        self.ensure_one()
        return

    def return_booking_history(self, date_from=None, date_to=None, booking_type=None):
        self.ensure_one()
        domain = [('partner_id', '=', self.id)]
        if date_from:
            domain.append(('datetime_start', '>=', date_from))
        if date_to:
            domain.append(('datetime_start', '<=', date_to))
        if booking_type:
            domain.append(('booking_type', '=', booking_type))
        booking_ids = self.env['combined.booking.view'].search(domain)
        return booking_ids

    # Helper functions
    def _get_package_activity(self, package_type, activity_id):
        """
        return the list of packages (service package or credit package) that are still active (valid) for a member
        and which can be used for the product.activity
        :package_type: 'service' or 'credit'
        :activity_id: product.activity
        returns: recordset of service.package or credit.package
        """
        self.ensure_one()
        if package_type not in ['service', 'credit']:
            raise UserError('The method _get_package supports only "service", and "credit" package type')
        model_name = "%s.package" % package_type

        customer_package_ids = self.env[model_name].search([
            '&', '&',
                '|',
                    ('partner_id', '=', self.id),
                    ('shared_partner_ids', 'in', [self.id]),
                ('state', 'in', ['new', 'valid', 'extended']),
                '|',
                    ('extended_date', '>', fields.Date.today()),
                    ('extended_date', '=', False)
        ])

        package_product_ids = customer_package_ids.mapped('product_id')
        allowed_product_ids = package_product_ids.filtered(lambda r: activity_id in r.service_ids)
        allowed_package_ids = customer_package_ids.filtered(lambda r: r.product_id in allowed_product_ids)

        # return customer_package_ids
        return allowed_package_ids

    def _get_allowed_service(self):
        """
        For a singleton, return the list of services that the member can use, based on the existing and valid service
        and credit packages
        """
        domain = [
            '&', '&',
                '|', 
                    ('partner_id', '=', self.id),
                    ('shared_partner_ids', 'in', [self.id]),
                ('state', 'in', ['new', 'valid']),
                '|',
                    ('expiry_date', '>', fields.Date.today()),
                    ('expiry_date', '=', False),
        ]
        service_package_ids = self.env['service.package'].search(domain)
        credit_package_ids = self.env['credit.package'].search(domain)
        allowed_activity_ids = service_package_ids.mapped('product_id.service_ids') | credit_package_ids.mapped('product_id.service_ids')
        return allowed_activity_ids

    def has_allowed_service_type(self, service_type):
        """
        Return True when the member has at least one allowed service mapped to
        the given service type (product.activity.type).
        """
        self.ensure_one()
        if not service_type:
            return False
        allowed_activity_ids = self._get_allowed_service()
        allowed_type_ids = allowed_activity_ids.mapped('service_type_id')
        return service_type in allowed_type_ids

    def _get_valid_service_package(self):
        """
        For a singleton, return the list of valid service packages
        """
        domain = [('partner_id', '=', self.id), ('qty', '>', 0), ('state', 'in', ['new', 'valid']),
                  '|', ('expiry_date', '>', fields.Date.today()), ('expiry_date', '=', False)]
        service_package_ids = self.env['service.package'].search(domain)
        return service_package_ids

    def _get_valid_credit_package(self):
        """
        For a singleton, return the list of valid credit packages
        """
        domain = [('partner_id', '=', self.id), ('state', 'in', ['new', 'valid']),
                   '|', ('amount', '>', 0), ('free_credit', '>', 0),
                   '|', ('expiry_date', '>', fields.Date.today()), ('expiry_date', '=', False)]
        credit_package_ids = self.env['credit.package'].search(domain)
        return credit_package_ids

    def _get_credit_package_deduction(self, credit_package_id, activity_id):
        """
        For a singleton, return the amount to be deducted from the credit package.
        """
        self.ensure_one()
        price = activity_id.get_default_price()
        discount = credit_package_id.package_discount
        discounted_price = round(price * (100 - discount) / 100, 2)
        return discounted_price

    def action_open_packages(self):
        self.ensure_one()
        partner_id = self.id

        # Find all credit packages shared with this partner
        self.env.cr.execute("""
            SELECT package_id FROM credit_package_allowed_partner
            WHERE partner_id = %s
        """, (partner_id,))
        shared_credit_ids = [row[0] for row in self.env.cr.fetchall()]

        # Find all service packages shared with this partner
        self.env.cr.execute("""
            SELECT package_id FROM service_package_allowed_partner
            WHERE partner_id = %s
        """, (partner_id,))
        shared_service_ids = [row[0] for row in self.env.cr.fetchall()]

        # Combined adjusted IDs for the view (service IDs + 1000000)
        shared_ids = shared_credit_ids + [id + 1000000 for id in shared_service_ids]

        # Final domain: owned or shared
        domain = ['|', ('partner_id', '=', partner_id), ('id', 'in', shared_ids)]

        return {
            'type': 'ir.actions.act_window',
            'name': 'Packages',
            'res_model': 'combined.package.view',
            'view_mode': 'tree',
            'domain': domain,
            'context': dict(self.env.context, default_partner_id=self.id, active_partner_id=self.id),
        }

    def action_create_sale_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_partner_id': self.id,  # auto-select partner
            }
        }