# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from dateutil.relativedelta import relativedelta
from datetime import datetime, timedelta
import logging
import uuid

_logger = logging.getLogger(__name__)
_LIFECYCLE_WRITE_TOKEN = object()


CHECKIN_STATES = [
    ('legacy', 'Legacy'),
    ('pending', 'Pending'),
    ('blocked', 'Blocked'),
    ('waiting_rescan', 'Waiting for Rescan'),
    ('success', 'Successful'),
    ('failed', 'Failed'),
    ('cancelled', 'Cancelled'),
]

CHECKIN_TYPES = [
    ('class', 'Class'),
    ('gym', 'Gym'),
    ('pt', 'Personal Training'),
    ('wellness', 'Wellness'),
]

ALLOW_GYM_STATES = [
    ('none', 'Not Granted'),
    ('granted', 'Granted'),
    ('consumed', 'Consumed'),
    ('expired', 'Expired'),
    ('cancelled', 'Cancelled'),
]


class MemberCheckin(models.Model):
    _name = 'member.checkin'
    _description = 'Member Check-in'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'checkin_time desc'

    RESULT_CLASS_SUCCESS = 'CLASS_CHECKIN_SUCCESS'
    RESULT_GYM_SUCCESS = 'GYM_CHECKIN_SUCCESS'
    RESULT_PT_SUCCESS = 'PT_CHECKIN_SUCCESS'
    RESULT_R1_CLASS_LATE = 'R1_CLASS_LATE'
    RESULT_PACKAGE_NOT_ELIGIBLE_FOR_BRANCH = 'PACKAGE_NOT_ELIGIBLE_FOR_BRANCH'
    RESULT_BOOKING_CANCELLED = 'BOOKING_CANCELLED'
    RESULT_CLASS_INACTIVE = 'CLASS_INACTIVE'
    RESULT_MEMBER_SUSPENDED = 'MEMBER_SUSPENDED'
    RESULT_CHECKIN_NOT_ALLOWED = 'CHECKIN_NOT_ALLOWED'
    RESULT_DOMAIN_ERROR = 'DOMAIN_ERROR'
    RESULT_LEGACY_SUCCESS = 'LEGACY_SUCCESS'
    RESULT_LEGACY_UNKNOWN = 'LEGACY_UNKNOWN'

    _ALLOWED_STATE_TRANSITIONS = {
        'legacy': set(),
        'pending': {'blocked', 'success', 'failed'},
        'blocked': {'waiting_rescan', 'cancelled'},
        'waiting_rescan': {'success', 'blocked', 'failed', 'cancelled'},
        'success': set(),
        'failed': set(),
        'cancelled': set(),
    }

    _LIFECYCLE_WRITE_FIELDS = {
        'partner_id', 'company_id', 'checkin_uuid', 'checkin_time', 'checkin_type',
        'state', 'result_code', 'origin_block_code', 'remarks',
        'request_id', 'rescan_request_id', 'rescan_request_aliases',
        'first_scan_at', 'rescan_at', 'completed_at', 'business_date',
        'r1_class_booking_id', 'service_package_id', 'allow_gym_state',
        'allow_gym_granted_by_id', 'allow_gym_granted_at',
        'allow_gym_expires_at', 'allow_gym_consumed_at',
        'allow_gym_cancelled_by_id', 'allow_gym_cancelled_at',
        'allow_gym_package_id', 'version', 'sync_sequence',
        'class_booking_id', 'service_booking_id', 'class_booking_ids',
        'trainer_booking_ids', 'package_usage_ids', 'gym_entry_log_id',
    }
    _LIFECYCLE_CREATE_FIELDS = {
        'checkin_uuid', 'state', 'result_code', 'origin_block_code',
        'request_id', 'rescan_request_id', 'rescan_request_aliases',
        'rescan_at', 'completed_at', 'r1_class_booking_id',
        'allow_gym_state', 'allow_gym_granted_by_id',
        'allow_gym_granted_at', 'allow_gym_expires_at',
        'allow_gym_consumed_at', 'allow_gym_cancelled_by_id',
        'allow_gym_cancelled_at', 'allow_gym_package_id',
        'version', 'sync_sequence',
    }

    _sql_constraints = [
        (
            'member_checkin_uuid_unique',
            'unique(checkin_uuid)',
            'The check-in identifier must be unique.',
        ),
        (
            'member_checkin_request_id_unique',
            'unique(request_id)',
            'This kiosk scan request has already been processed.',
        ),
        (
            'member_checkin_rescan_request_id_unique',
            'unique(rescan_request_id)',
            'This kiosk rescan request has already been processed.',
        ),
    ]

    def _auto_init(self):
        result = super()._auto_init()
        self.env.cr.execute(
            """
            CREATE INDEX IF NOT EXISTS member_checkin_rescan_aliases_gin_idx
                ON member_checkin USING gin (rescan_request_aliases)
            """
        )
        return result

    name = fields.Char('Reference', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Member', required=True, tracking=True, readonly=True)
    membership = fields.Char(string="Membership ID", related="partner_id.membership", readonly=True)
    
    # Check-in details
    checkin_time = fields.Datetime('Check-in Time', default=fields.Datetime.now, required=True, tracking=True, readonly=True)
    company_id = fields.Many2one('res.company', string='Branch', default=lambda self: self.env.company, tracking=True, readonly=True)

    # Durable kiosk attempt/result state
    checkin_uuid = fields.Char(
        index=True,
        copy=False,
        readonly=True,
        default=lambda self: str(uuid.uuid4()),
    )
    state = fields.Selection(CHECKIN_STATES, default='pending', tracking=True)
    result_code = fields.Char(index=True)
    origin_block_code = fields.Char(index=True)
    remarks = fields.Text()
    request_id = fields.Char(index=True, copy=False)
    rescan_request_id = fields.Char(index=True, copy=False)
    rescan_request_aliases = fields.Json(default=list, copy=False)
    first_scan_at = fields.Datetime(index=True)
    rescan_at = fields.Datetime(index=True)
    completed_at = fields.Datetime(index=True)
    business_date = fields.Date(index=True)
    r1_class_booking_id = fields.Many2one('class.booking', index=True)
    service_package_id = fields.Many2one('service.package')
    allow_gym_state = fields.Selection(ALLOW_GYM_STATES, default='none')
    allow_gym_granted_by_id = fields.Many2one('res.users')
    allow_gym_granted_at = fields.Datetime()
    allow_gym_expires_at = fields.Datetime(index=True)
    allow_gym_consumed_at = fields.Datetime()
    allow_gym_cancelled_by_id = fields.Many2one('res.users')
    allow_gym_cancelled_at = fields.Datetime()
    allow_gym_package_id = fields.Many2one('service.package')
    version = fields.Integer(default=1)
    sync_sequence = fields.Integer(index=True)
    
    # Booking references (legacy single booking support)
    class_booking_id = fields.Many2one('class.booking', string='Class Booking', tracking=True, readonly=True)
    service_booking_id = fields.Many2one('service.booking', string='Service Booking', tracking=True, readonly=True)
    
    # Multiple booking support for new check-in flow
    class_booking_ids = fields.Many2many('class.booking', 'member_checkin_class_booking_rel', 
                                         'checkin_id', 'class_booking_id', 
                                         string='Class Bookings', readonly=True)
    trainer_booking_ids = fields.Many2many('trainer.booking', 'member_checkin_trainer_booking_rel',
                                           'checkin_id', 'trainer_booking_id',
                                           string='Trainer Bookings', readonly=True)
    package_usage_ids = fields.Many2many('package.usage', 'member_checkin_package_usage_rel',
                                        'checkin_id', 'package_usage_id',
                                        string='Package Usages', readonly=True)
    gym_entry_log_id = fields.Many2one('gym.entry.log', string='Gym Entry Log', readonly=True)
    
    # Check-in type
    checkin_type = fields.Selection(
        CHECKIN_TYPES,
        string='Check-in Type',
        tracking=True,
    )
    
    # Smart button counts
    class_booking_count = fields.Integer('Class booking count', compute='_compute_class_booking_count', readonly=True)
    service_booking_count = fields.Integer('Service Bookings', compute='_compute_service_booking_count', readonly=True)
    trainer_booking_count = fields.Integer('PT Bookings', compute='_compute_trainer_booking_count', readonly=True)
    # Location tracking
    latitude = fields.Float('Check-in Latitude', digits=(16, 8), default=0, readonly=True)
    longitude = fields.Float('Check-in Longitude', digits=(16, 8), default=0, readonly=True)

    @api.depends('trainer_booking_ids')
    def _compute_trainer_booking_count(self):
        """Compute count of PT bookings for smart button"""
        for record in self:
            record.trainer_booking_count = len(record.trainer_booking_ids) if record.trainer_booking_ids else 0

    @api.constrains(
        'state',
        'checkin_type',
        'result_code',
        'origin_block_code',
        'allow_gym_state',
        'allow_gym_consumed_at',
    )
    def _check_allow_gym_state_consistency(self):
        for record in self:
            expected_success_type = {
                self.RESULT_CLASS_SUCCESS: 'class',
                self.RESULT_GYM_SUCCESS: 'gym',
                self.RESULT_PT_SUCCESS: 'pt',
            }.get(record.result_code)
            is_successful_r1_gym_rescan = (
                record.state == 'success'
                and record.checkin_type == 'gym'
                and record.result_code == self.RESULT_GYM_SUCCESS
                and record.origin_block_code == self.RESULT_R1_CLASS_LATE
            )
            if (
                record.allow_gym_state == 'consumed'
                and not record.allow_gym_consumed_at
            ):
                raise ValidationError(
                    _('Consumed Allow Gym access requires a consumption timestamp.')
                )
            if (
                record.allow_gym_state == 'consumed'
                and not is_successful_r1_gym_rescan
            ):
                raise ValidationError(
                    _('Consumed Allow Gym access requires a successful R1 gym rescan.')
                )
            if record.allow_gym_consumed_at and not (
                record.allow_gym_state == 'consumed'
                and is_successful_r1_gym_rescan
            ):
                raise ValidationError(
                    _('A consumption timestamp requires the consumed Allow Gym state.')
                )
            if record.state == 'waiting_rescan' and not (
                record.checkin_type == 'gym'
                and record.result_code == self.RESULT_R1_CLASS_LATE
                and record.origin_block_code == self.RESULT_R1_CLASS_LATE
                and record.allow_gym_state == 'granted'
            ):
                raise ValidationError(
                    _('Waiting for rescan requires the R1 late-class block state.')
                )
            if record.allow_gym_state == 'granted' and record.state != 'waiting_rescan':
                raise ValidationError(
                    _('A granted Allow Gym permission requires waiting for rescan.')
                )
            if record.allow_gym_state in {'cancelled', 'expired'} and not (
                record.origin_block_code == self.RESULT_R1_CLASS_LATE
                and record.state in {'blocked', 'failed', 'cancelled'}
            ):
                raise ValidationError(
                    _('A closed Allow Gym permission requires retained R1 audit.')
                )
            if record.state == 'blocked' and not (
                record.checkin_type == 'class'
                and record.result_code == self.RESULT_R1_CLASS_LATE
                and record.origin_block_code == self.RESULT_R1_CLASS_LATE
                and record.allow_gym_state in {'none', 'cancelled', 'expired'}
            ):
                raise ValidationError(
                    _('A blocked check-in requires the exact R1 late-class result.')
                )
            if expected_success_type and not (
                record.state == 'success'
                and record.checkin_type == expected_success_type
            ):
                raise ValidationError(
                    _('The successful check-in result does not match its state and type.')
                )
            if record.state == 'success' and not record.result_code:
                raise ValidationError(
                    _('A successful check-in requires a terminal result.')
                )
            if record.state == 'pending' and (
                record.result_code or record.allow_gym_state != 'none'
            ):
                raise ValidationError(
                    _('A pending check-in cannot carry a terminal result or permission.')
                )

    @api.depends('class_booking_id', 'class_booking_ids')
    def _compute_class_booking_count(self):
        """Compute count of class bookings for smart button"""
        for record in self:
            count = len(record.class_booking_ids) if record.class_booking_ids else (1 if record.class_booking_id else 0)
            record.class_booking_count = count

    @api.depends('service_booking_id')
    def _compute_service_booking_count(self):
        """Compute count of service bookings for smart button"""
        for record in self:
            record.service_booking_count = 1 if record.service_booking_id else 0

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to validate check-in"""
        if (
            not self.env.su
            and self.env.context.get('_am_fitness_kiosk_lifecycle_write')
            is not _LIFECYCLE_WRITE_TOKEN
            and any(
                set(vals).intersection(self._LIFECYCLE_CREATE_FIELDS)
                for vals in vals_list
            )
        ):
            raise AccessError(
                _('Check-in audit fields can be changed only by the lifecycle service.')
            )
        for vals in vals_list:
            if vals.get('class_booking_id') and vals.get('service_booking_id'):
                raise ValidationError(
                    _('A check-in cannot be linked to both a class booking and service booking simultaneously.')
                )
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code('member.checkin') or _('New')
            vals['sync_sequence'] = self._next_sync_sequence()
        return super().create(vals_list)

    @api.model_create_multi
    def _create_lifecycle_records(self, vals_list):
        return self.with_context(
            _am_fitness_kiosk_lifecycle_write=_LIFECYCLE_WRITE_TOKEN
        ).create(vals_list)

    def write(self, vals):
        if (
            set(vals).intersection(self._LIFECYCLE_WRITE_FIELDS)
            and self.env.context.get('_am_fitness_kiosk_lifecycle_write')
            is not _LIFECYCLE_WRITE_TOKEN
        ):
            raise AccessError(
                _('Check-in audit fields can be changed only by the lifecycle service.')
            )
        return super().write(vals)

    def _write_lifecycle_values(self, vals):
        return self.with_context(
            _am_fitness_kiosk_lifecycle_write=_LIFECYCLE_WRITE_TOKEN
        ).write(vals)

    def unlink(self):
        """Keep check-ins and their dependent audit records permanently."""
        raise AccessError(_('Check-in records are permanent audit records.'))

    @api.model
    def _next_sync_sequence(self):
        self.env.cr.execute(
            'SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)',
            ['member.checkin.sync'],
        )
        sequence = self.env.ref('am_fitness_kiosk.seq_member_checkin_sync')
        return int(sequence.next_by_id())

    def _lock_for_update(self):
        self.ensure_one()
        self.env.cr.execute(
            f"SELECT id FROM {self._table} WHERE id = %s FOR UPDATE",
            [self.id],
        )
        return self

    def _transition(
        self,
        expected_states,
        new_state,
        expected_version=None,
        values=None,
    ):
        self.ensure_one()
        self._lock_for_update()
        self.invalidate_recordset()

        if self.state not in expected_states:
            raise UserError(_('This check-in is no longer in the expected state.'))
        if expected_version is not None and self.version != expected_version:
            raise UserError(_('This check-in changed. Refresh and try again.'))
        if new_state not in self._ALLOWED_STATE_TRANSITIONS[self.state]:
            raise UserError(_('This check-in state transition is not allowed.'))

        vals = dict(values or {})
        vals.update({
            'state': new_state,
            'version': self.version + 1,
            'sync_sequence': self._next_sync_sequence(),
        })
        self._write_lifecycle_values(vals)
        self._publish_monitor_invalidation()
        return self

    def _advance_audit_revision_locked(self):
        """Make an audit-only child change visible to cursor consumers."""
        self.ensure_one()
        self._lock_for_update()
        self.invalidate_recordset(["version", "sync_sequence"])
        self._write_lifecycle_values(
            {
                "version": self.version + 1,
                "sync_sequence": self._next_sync_sequence(),
            }
        )
        self._publish_monitor_invalidation()
        return self

    def _monitor_invalidation_projection(self):
        self.ensure_one()
        return {
            'checkin_id': self.id,
            'checkin_uuid': self.checkin_uuid,
            'branch_id': self.company_id.id,
            'state': self.state,
            'version': self.version,
            'sync_sequence': self.sync_sequence,
        }

    def _monitor_invalidation_projection_list(self):
        return [record._monitor_invalidation_projection() for record in self]

    def _publish_monitor_invalidation(self):
        for checkin in self:
            checkin.ensure_one()
            self.env['bus.bus']._sendone(
                'kiosk.monitor.branch.%s' % checkin.company_id.id,
                'kiosk_monitor_checkin',
                checkin._monitor_invalidation_projection(),
            )

    def _grant_allow_gym_locked(self, expected_version, actor_id=None):
        self.ensure_one()
        self._lock_for_update()
        self.invalidate_recordset()

        if self.version != expected_version:
            raise UserError(
                _('This check-in changed. Refresh the monitor and try again.')
            )
        if (
            self.state != 'blocked'
            or self.result_code != self.RESULT_R1_CLASS_LATE
            or self.origin_block_code != self.RESULT_R1_CLASS_LATE
        ):
            raise UserError(
                _(
                    'Allow Gym is available only for an active R1 '
                    'late-class check-in.'
                )
            )
        if self.allow_gym_state != 'none':
            raise UserError(
                _(
                    'Allow Gym has already been granted or used for this '
                    'check-in.'
                )
            )

        now = fields.Datetime.now()
        package = self.env['service.package']._get_usable_gym_package(
            self.partner_id,
            self.company_id,
            now,
        )
        if not package:
            raise UserError(_('No gym package is eligible for this branch.'))

        self._transition(
            expected_states={'blocked'},
            new_state='waiting_rescan',
            expected_version=expected_version,
            values={
                'checkin_type': 'gym',
                'allow_gym_state': 'granted',
                'allow_gym_package_id': package.id,
                'allow_gym_granted_by_id': actor_id
                or self.env.context.get('monitor_actor_id')
                or self.env.user.id,
                'allow_gym_granted_at': now,
                'allow_gym_expires_at': now
                + relativedelta(
                    minutes=self.company_id.kiosk_allow_gym_lifetime_minutes
                ),
                'remarks': _(
                    'Front desk authorized one gym rescan after R1 '
                    'late-class block.'
                ),
            },
        )
        return self._monitor_invalidation_projection()

    def _cancel_allow_gym_locked(self, expected_version, actor_id=None):
        self.ensure_one()
        self._lock_for_update()
        self.invalidate_recordset()

        if self.version != expected_version:
            raise UserError(
                _('This check-in changed. Refresh the monitor and try again.')
            )
        if not (
            self.state == 'waiting_rescan'
            and self.result_code == self.RESULT_R1_CLASS_LATE
            and self.origin_block_code == self.RESULT_R1_CLASS_LATE
            and self.allow_gym_state == 'granted'
        ):
            raise UserError(
                _('Only a current unconsumed Allow Gym grant can be cancelled.')
            )

        now = self._allow_gym_server_now()
        if self._expire_locked_allow_gym_if_due(now, expected_version):
            return self._monitor_invalidation_projection()

        self._transition(
            expected_states={'waiting_rescan'},
            new_state='blocked',
            expected_version=expected_version,
            values={
                'checkin_type': 'class',
                'allow_gym_state': 'cancelled',
                'allow_gym_cancelled_by_id': actor_id
                or self.env.context.get('monitor_actor_id')
                or self.env.user.id,
                'allow_gym_cancelled_at': now,
                'remarks': _('Front desk cancelled the unused Allow Gym grant.'),
            },
        )
        return self._monitor_invalidation_projection()

    @api.model
    def _allow_gym_server_now(self):
        return fields.Datetime.to_datetime(fields.Datetime.now())

    def _expire_locked_allow_gym_if_due(self, now, expected_version):
        self.ensure_one()
        now = fields.Datetime.to_datetime(now)
        if not (
            self.allow_gym_expires_at
            and now > self.allow_gym_expires_at
        ):
            return False

        self._transition(
            expected_states={'waiting_rescan'},
            new_state='blocked',
            expected_version=expected_version,
            values={
                'checkin_type': 'class',
                'allow_gym_state': 'expired',
                'remarks': _(
                    'Allow Gym permission expired without successful rescan.'
                ),
            },
        )
        return True

    @api.model
    def _expire_allow_gym_grants(self, now=None):
        now = fields.Datetime.to_datetime(now or self._allow_gym_server_now())
        due_grants = self.search(
            [
                ('state', '=', 'waiting_rescan'),
                ('allow_gym_state', '=', 'granted'),
                ('allow_gym_expires_at', '!=', False),
                ('allow_gym_expires_at', '<', now),
            ],
            order='allow_gym_expires_at asc, id asc',
        )
        expired_count = 0
        for checkin in due_grants:
            checkin._lock_for_update()
            checkin.invalidate_recordset()
            if not (
                checkin.state == 'waiting_rescan'
                and checkin.allow_gym_state == 'granted'
                and checkin.allow_gym_expires_at
            ):
                continue
            if checkin._expire_locked_allow_gym_if_due(
                now, checkin.version
            ):
                expired_count += 1
        return expired_count

    def name_get(self):
        """Custom name display"""
        result = []
        for record in self:
            name = f"{record.partner_id.name} - {fields.Datetime.to_string(record.checkin_time)}"
            result.append((record.id, name))
        return result

    def action_view_class_booking(self):
        """Action to view the related class booking"""
        self.ensure_one()
        if not self.class_booking_ids:
            raise UserError(_('No class booking linked to this check-in.'))
        if len(self.class_booking_ids) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Class Booking'),
                'res_model': 'class.booking',
                'res_id': self.class_booking_ids.id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Class Bookings'),
                'res_model': 'class.booking',
                'domain': [('id', 'in', self.class_booking_ids.ids)],
                'view_mode': 'tree,form',
                'target': 'current',
            }
    def action_view_service_booking(self):
        """Action to view the related service booking"""
        self.ensure_one()
        if not self.service_booking_id:
            raise UserError(_('No service booking linked to this check-in.'))
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Service Booking'),
            'res_model': 'service.booking',
            'res_id': self.service_booking_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
    def action_view_pt_booking(self):
        """Action to view the related pt booking"""
        self.ensure_one()
        if not self.trainer_booking_ids:
            raise UserError(_('No PT booking linked to this check-in.'))

        if len(self.trainer_booking_ids) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': _('PT Booking'),
                'res_model': 'trainer.booking',
                'res_id': self.trainer_booking_ids.id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': _('PT Bookings'),
                'res_model': 'trainer.booking',
                'domain': [('id', 'in', self.trainer_booking_ids.ids)],
                'view_mode': 'tree,form',
                'target': 'current',
            }
    def _find_active_class_booking(self, partner, checkin_time):
        """
        Find active class booking for the member at the given time
        
        Args:
            partner: res.partner record
            checkin_time: datetime of check-in
            
        Returns:
            class.booking record or False
        """
        # Look for class bookings that are active (booked or waiting_list) 
        # and the check-in time is within the class time window
        domain = [
            ('partner_id', '=', partner.id),
            ('state', 'in', ['booked', 'waiting_list']),
            ('class_start_datetime', '<=', checkin_time),
            ('class_end_datetime', '>=', checkin_time),
        ]
        
        class_bookings = self.env['class.booking'].search(domain, limit=1)
        return class_bookings[0] if class_bookings else False

    def _find_active_service_booking(self, partner, checkin_time):
        """
        Find active service booking for the member at the given time
        
        Args:
            partner: res.partner record
            checkin_time: datetime of check-in
            
        Returns:
            service.booking record or False
        """
        # Look for service bookings that are confirmed and the check-in time 
        # is within the service time window
        domain = [
            ('partner_id', '=', partner.id),
            ('state', '=', 'confirmed'),
            ('datetime_start', '<=', checkin_time),
            ('datetime_end', '>=', checkin_time),
        ]
        
        service_bookings = self.env['service.booking'].search(domain, limit=1)
        return service_bookings[0] if service_bookings else False

    @api.constrains('class_booking_id', 'service_booking_id')
    def _check_booking_references(self):
        """Ensure only one booking reference is provided"""
        for record in self:
            if record.class_booking_id and record.service_booking_id:
                raise ValidationError(_('A check-in cannot be linked to both a class booking and service booking simultaneously.'))
