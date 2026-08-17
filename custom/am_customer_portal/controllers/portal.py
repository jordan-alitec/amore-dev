from odoo import http
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
from odoo.osv.expression import OR
import logging

_logger = logging.getLogger(__name__)


class CustomerPortalInherit(CustomerPortal):

    OPTIONAL_BILLING_FIELDS = CustomerPortal.OPTIONAL_BILLING_FIELDS + [
        'mobile',
        'birthdate',
        'membership',
    ]

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        values.pop('quotation_count', None)

        if 'service_booking_count' in counters:
            count = request.env['service.booking'].sudo().search_count([
                ('partner_id', '=', request.env.user.partner_id.id),
            ])
            values['service_booking_count'] = str(count)

        if 'class_booking_count' in counters:
            count = request.env['class.booking'].sudo().search_count([
                ('partner_id', '=', request.env.user.partner_id.id),
            ])
            values['class_booking_count'] = str(count)
        return values

    def _get_service_booking_searchbar_sortings(self):
        return {
            'date': {'label': 'Newest', 'order': 'create_date desc'},
            'name': {'label': 'Reference', 'order': 'name asc'},
            'state': {'label': 'Status', 'order': 'state'},
        }

    def _prepare_service_booking_portal_values(self, page=1, date_begin=None, date_end=None, sortby=None, **kwargs):
        Booking = request.env['service.booking']
        
        if not sortby:
            sortby = 'date'
        
        partner = request.env.user.partner_id
        
        values = self._prepare_portal_layout_values()
        
        domain = [('partner_id', '=', partner.id)]
        if date_begin and date_end:
            domain += [('create_date', '>=', date_begin), ('create_date', '<=', date_end)]
                
        searchbar_sortings = self._get_service_booking_searchbar_sortings()
        sort_order = searchbar_sortings[sortby]['order']
        
        booking_count = Booking.sudo().search_count(domain)
        
        pager_values = portal_pager(
            url="/my/service_bookings",
            total=booking_count,
            page=page,
            step=self._items_per_page,
            url_args={'date_begin': date_begin, 'date_end': date_end, 'sortby': sortby},
        )
        
        bookings = Booking.sudo().search(
            domain,
            order=sort_order,
            limit=self._items_per_page,
            offset=pager_values['offset']
        )
        
        values.update({
            'bookings': bookings.sudo(),
            'page_name': 'service_bookings',
            'bookings_count': booking_count,
            'pager': pager_values,
            'default_url': '/my/service_bookings',
            'searchbar_sortings': searchbar_sortings,
            'sortby': sortby,
            'date_begin': date_begin,
            'date_end': date_end,
        })
        
        return values

    @http.route(['/my/service_bookings', '/my/service_bookings/page/<int:page>'],type='http', auth="user", website=True, sitemap=False)
    def portal_my_service_bookings(self, page=1, date_begin=None, date_end=None, sortby=None, **kw):

        values = self._prepare_service_booking_portal_values(
            page=page,
            date_begin=date_begin,
            date_end=date_end,
            sortby=sortby,
            **kw
        )
        
        history_ids = values['bookings'].ids[:100]
        request.session['my_service_bookings_history'] = history_ids
        values['page_name'] = 'service_bookings'
        
        return request.render("am_customer_portal.portal_my_service_bookings", values)

    def _get_class_booking_searchbar_sortings(self):
        return {
            'date': {'label': 'Newest', 'order': 'create_date desc'},
            'class_start_date': {'label': 'Class Start Date', 'order': 'class_start_datetime desc'},
            'state': {'label': 'Status', 'order': 'state'},
        }


    def _prepare_class_booking_portal_values(self, page=1, date_begin=None, date_end=None, sortby=None, **kwargs):
        Booking = request.env['class.booking']
        
        if not sortby:
            sortby = 'date'
        
        partner = request.env.user.partner_id
        
        values = self._prepare_portal_layout_values()
        
        domain = [('partner_id', '=', partner.id)]
        if date_begin and date_end:
            domain += [('create_date', '>=', date_begin), ('create_date', '<=', date_end)]
                
        searchbar_sortings = self._get_class_booking_searchbar_sortings()
        sort_order = searchbar_sortings[sortby]['order']
        
        booking_count = Booking.sudo().search_count(domain)
        
        pager_values = portal_pager(
            url="/my/class_bookings",
            total=booking_count,
            page=page,
            step=self._items_per_page,
            url_args={'date_begin': date_begin, 'date_end': date_end, 'sortby': sortby},
        )
        
        bookings = Booking.sudo().search(
            domain,
            order=sort_order,
            limit=self._items_per_page,
            offset=pager_values['offset']
        )
        
        values.update({
            'bookings': bookings.sudo(),
            'page_name': 'class_bookings',
            'bookings_count': booking_count,
            'pager': pager_values,
            'default_url': '/my/class_bookings',
            'searchbar_sortings': searchbar_sortings,
            'sortby': sortby,
            'date_begin': date_begin,
            'date_end': date_end,
        })
        
        return values


    @http.route(['/my/class_bookings', '/my/class_bookings/page/<int:page>'],type='http', auth="user", website=True, sitemap=False)
    def portal_my_class_bookings(self, page=1, date_begin=None, date_end=None, sortby=None, **kw):
        
        values = self._prepare_class_booking_portal_values(
            page=page,
            date_begin=date_begin,
            date_end=date_end,
            sortby=sortby,
            **kw
        )
        
        history_ids = values['bookings'].ids[:100]
        request.session['my_class_bookings_history'] = history_ids
        values['page_name'] = 'class_bookings'
        
        return request.render("am_customer_portal.portal_my_class_bookings", values)

    @http.route(['/my/therapy/order/<int:booking_order_id>'],
            type='http', auth="user", website=True, sitemap=False)
    def portal_therapy_order_detail(self, booking_order_id, **kwargs):

        booking = request.env['service.booking'].sudo().browse(booking_order_id)

        if not booking.exists():
            return request.redirect('/my/service_bookings')

        if booking.partner_id != request.env.user.partner_id:
            return request.redirect('/my/service_bookings')

        therapy_order = booking.therapy_order_id

        if not therapy_order:
            return request.redirect('/my/service_bookings')

        lines = therapy_order.line_ids.sudo()

        values = {
            'booking': booking,
            'therapy_order': therapy_order,
            'lines': lines,
            'page_name': 'therapy_order_detail',
            'default_url': '/my/service_bookings',
        }

        return request.render(
            "am_customer_portal.portal_therapy_order_detail",
            values
        )
