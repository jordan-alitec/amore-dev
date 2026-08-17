from odoo import http, fields
from odoo.http import request
from datetime import datetime
from dateutil.relativedelta import relativedelta
from .general import AmoreApiController


class MemberAPI(AmoreApiController):

    @staticmethod
    def _api_service_booking_state(state, expose_waitlist=False):
        """
        Normalize service.booking state for mobile API: only pending, confirmed, completed, cancelled.
        """
        if not state:
            return 'pending'
        if expose_waitlist and state == 'waiting_list':
            return 'waitlist'
        normalized = {
            'pending': 'pending',
            'waiting_list': 'pending',
            'confirmed': 'confirmed',
            'cancelled': 'cancelled',
            'absent': 'completed',
            'checked_in': 'completed',
            'checked_out': 'completed',
        }
        return normalized.get(state, 'pending')

    @http.route('/amore/api/member/package', type='http', auth='none', methods=['GET'], csrf=False)
    def get_member_packages(self, **kw):
        """Return all active packages (owned + shared) for a member."""
        err = self._check_api_key()
        if err:
            return err

        membership_id = (kw.get('membership_id') or '').strip()
        if not membership_id:
            return request.make_json_response(
                self._error_response("membership_id is required"),
                status=400,
            )

        partner = request.env['res.partner'].sudo().search(
            [('membership', '=', membership_id)],
            limit=1,
        )
        if not partner:
            return request.make_json_response(
                self._error_response("Member not found"),
                status=404,
            )

        active_states = ['new', 'valid', 'extended']
        packages = request.env['combined.package.view'].sudo().search([
            '&',
            ('state', 'in', active_states),
            ('partner_id', '=', partner.id),
        ])

        payload = {
            'success': True,
            'membership_id': membership_id,
            'packages': [
                {
                    'id': package.id,
                    # 'package_id': package.package_id,
                    # 'type': package.type,
                    # 'state': package.state,
                    # 'is_shared': package.shared,
                    # 'owner_id': package.partner_id.id,
                    # 'owner_name': package.partner_id.name,
                    # 'product_id': package.product_id.id if package.product_id else False,
                    'product_code': package.product_code,
                    # 'receipt': package.receipt,
                    'division': package.division,
                    'remaining': package.remaining if package.remaining < 5000 else 'Unlimited',
                    'expiry_date': fields.Date.to_string(package.expiry) if package.expiry else 'Not Started',
                }
                for package in packages
            ],
        }

        return request.make_json_response(payload, status=200)

    @http.route('/amore/api/members/booking', type='http', auth='none', methods=['GET'], csrf=False)
    def get_member_booking(self, **kw):
        """Get member bookings filtered by call_type and optional booking_type (service | trainer | class).

        Service booking states in the JSON are normalized to pending, confirmed, completed, cancelled.
        Optional status=waitlist filters bookings that are in the waiting list.
        """
        err = self._check_api_key()
        if err:
            return err

        # --- Params ---
        membership_id = (kw.get('membership_id') or '').strip()
        if not membership_id:
            return request.make_json_response(
                self._error_response("membership_id is required"),
                status=400,
            )

        call_type = (kw.get('call_type') or 'Past').strip().title()
        allowed_call_types = {'All', 'Future', 'Past'}
        if call_type not in allowed_call_types:
            return request.make_json_response(
                self._error_response("call_type must be one of: All, Future, Past"),
                status=400,
            )

        booking_type = (kw.get('booking_type') or kw.get('booking_Type') or '').strip().lower()
        allowed_booking_types = {'service', 'trainer', 'class', ''}
        if booking_type not in allowed_booking_types:
            return request.make_json_response(
                self._error_response("booking_type must be one of: service, trainer, class (or omit for all)"),
                status=400,
            )
        booking_type_filter = booking_type or None

        status = (kw.get('status') or '').strip().lower()
        status_aliases = {
            'waitlist': 'waiting_list',
            'waiting_list': 'waiting_list',
        }
        allowed_statuses = set(status_aliases) | {'', 'all'}
        if status not in allowed_statuses:
            return request.make_json_response(
                self._error_response("status must be waitlist (or omit for all)"),
                status=400,
            )
        status_filter = status_aliases.get(status)

        # --- Lookup member ---
        partner = request.env['res.partner'].sudo().search(
            [('membership', '=', membership_id)],
            limit=1,
        )
        if not partner:
            return request.make_json_response(
                self._error_response("Member not found"),
                status=404,
            )

        now_dt = fields.Datetime.now()
        window = relativedelta(months=2)

        if call_type == 'Future':
            date_from = now_dt
            date_to = now_dt + window
        elif call_type == 'Past':
            date_from = now_dt - window
            date_to = now_dt
        else:  # All
            date_from = now_dt - window
            date_to = now_dt + window

        bookings = partner.return_booking_history(
            date_from=date_from,
            date_to=date_to,
            booking_type=booking_type_filter,
        )
        if status_filter:
            bookings = bookings.filtered(lambda booking: booking.state == status_filter)

        def booking_state_for_api(booking):
            if status_filter == 'waiting_list' and booking.state == 'waiting_list':
                return 'waitlist'
            if booking.booking_type == 'service':
                return self._api_service_booking_state(
                    booking.state,
                    expose_waitlist=status_filter == 'waiting_list',
                )
            return booking.state

        def class_type_name_for_api(booking):
            schedule = booking.class_schedule_id
            class_type = schedule.class_id if schedule else False
            return class_type.name if class_type else ''

        def booking_name_for_api(booking):
            if booking.booking_type == 'class':
                return class_type_name_for_api(booking) or booking.name
            return booking.name

        def booking_display_for_api(booking):
            if booking.booking_type == 'class':
                return class_type_name_for_api(booking) or booking.booking_display
            return booking.booking_display

        response_payload = {
            'success': True,
            'membership_id': membership_id,
            'call_type': call_type,
            'booking_type': booking_type_filter or 'all',
            'status': 'waitlist' if status_filter == 'waiting_list' else 'all',
            'date_from': fields.Datetime.to_string(date_from),
            'date_to': fields.Datetime.to_string(date_to),
            'bookings': [
                {
                    'booking_id': booking.original_id,
                    'name': booking_name_for_api(booking),
                    'booking_date': booking.datetime_start,
                    'instructor': booking.instructor_display,
                    'display_name': booking_display_for_api(booking),
                    'state': booking_state_for_api(booking),
                    'type': booking.booking_type,
                    'branch': booking.company_id.company_registry,
                    'spot': booking.spot_number if booking.spot_number else None,
                }
                for booking in bookings
            ],
        }

        return request.make_json_response(response_payload, status=200)

    @http.route('/amore/api/member/attendance', type='http', auth='none', methods=['GET'], csrf=False)
    def get_member_attendance(self, **kw):
        """Return member attendance: class bookings with state='attended' and trainer bookings with state='complete'."""
        err = self._check_api_key()
        if err:
            return err

        membership_id = (kw.get('membership_id') or '').strip()
        if not membership_id:
            return request.make_json_response(
                self._error_response("membership_id is required"),
                status=400,
            )

        partner = request.env['res.partner'].sudo().search(
            [('membership', '=', membership_id)],
            limit=1,
        )
        if not partner:
            return request.make_json_response(
                self._error_response("Member not found"),
                status=404,
            )

        # Optional date filter (date strings YYYY-MM-DD)
        date_from_str = (kw.get('date_from') or '').strip()
        date_to_str = (kw.get('date_to') or '').strip()
        date_from_dt = None
        date_to_dt = None
        if date_from_str:
            try:
                date_from_dt = datetime.strptime(date_from_str, '%Y-%m-%d')
            except ValueError:
                pass
        if date_to_str:
            try:
                date_to_dt = datetime.strptime(date_to_str, '%Y-%m-%d').replace(hour=23, minute=59, second=59, microsecond=999999)
            except ValueError:
                pass

        # Class attendance: class.booking with state = 'attended'
        class_domain = [
            ('partner_id', '=', partner.id),
            ('state', '=', 'attended'),
        ]
        if date_from_dt:
            class_domain.append(('class_start_datetime', '>=', date_from_dt))
        if date_to_dt:
            class_domain.append(('class_start_datetime', '<=', date_to_dt))

        class_bookings = request.env['class.booking'].sudo().search(
            class_domain,
            order='class_start_datetime desc',
        )

        # Trainer attendance: trainer.booking with state = 'complete'
        trainer_domain = [
            ('partner_id', '=', partner.id),
            ('state', '=', 'complete'),
        ]
        if date_from_dt:
            trainer_domain.append(('datetime_start', '>=', date_from_dt))
        if date_to_dt:
            trainer_domain.append(('datetime_start', '<=', date_to_dt))

        trainer_bookings = request.env['trainer.booking'].sudo().search(
            trainer_domain,
            order='datetime_start desc',
        )

        def format_class_attendance(booking):
            return {
                'id': booking.id,
                'type': 'class',
                'class_name': booking.class_schedule_id.name if booking.class_schedule_id else '',
                'start_datetime': fields.Datetime.to_string(booking.class_start_datetime) if booking.class_start_datetime else None,
                'end_datetime': fields.Datetime.to_string(booking.class_end_datetime) if booking.class_end_datetime else None,
                'instructor': booking.class_schedule_id.instructor_id.name if booking.class_schedule_id and booking.class_schedule_id.instructor_id else '',
                'location': booking.class_schedule_id.location if booking.class_schedule_id else '',
                'state': booking.state,
                'branch': booking.company_id.name if booking.company_id else '',
            }

        def format_trainer_attendance(booking):
            activity_type = ''
            if getattr(booking, 'activity_type_id', None) and booking.activity_type_id:
                activity_type = booking.activity_type_id.name
            location = getattr(booking, 'location', None) or ''
            return {
                'id': booking.id,
                'type': 'trainer',
                'trainer_name': booking.trainer_id.name if booking.trainer_id else '',
                'start_datetime': fields.Datetime.to_string(booking.datetime_start) if booking.datetime_start else None,
                'end_datetime': fields.Datetime.to_string(booking.datetime_end) if booking.datetime_end else None,
                'activity_type': activity_type,
                'location': location,
                'state': booking.state,
                'branch': booking.company_id.name if booking.company_id else '',
            }

        payload = {
            'success': True,
            'membership_id': membership_id,
            'class_attendance': [format_class_attendance(b) for b in class_bookings],
            'trainer_attendance': [format_trainer_attendance(b) for b in trainer_bookings],
        }

        return request.make_json_response(payload, status=200)

    @http.route('/amore/api/member/segments', type='http', auth='none', methods=['GET'], csrf=False)
    def get_member_segments(self, **kw):
        """Return all active segments with their members (segment name + member array)."""
        err = self._check_api_key()
        if err:
            return err

        segments = request.env['member.segment'].sudo().search([
            ('active', '=', True),
        ], order='sequence, name')

        def partner_to_dict(partner):
            return {
                'id': partner.id,
                'name': partner.name or '',
                'membership': partner.membership or '',
                'mobile': partner.mobile or '',
                'email': partner.email or '',
            }

        result = []
        for segment in segments:
            try:
                domain = segment._get_domain()
                partners = request.env['res.partner'].sudo().search(domain)
                result.append({
                    'id': segment.id,
                    'name': segment.name,
                    'members': [partner_to_dict(p) for p in partners],
                })
            except Exception:
                result.append({
                    'name': segment.name,
                    'members': [],
                })

        payload = {
            'success': True,
            'segments': result,
        }
        return request.make_json_response(payload, status=200)
