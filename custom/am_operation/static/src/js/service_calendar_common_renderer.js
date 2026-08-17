/** @odoo-module **/

import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { ServiceCalendarCommonPopover } from "@am_operation/js/service_calendar_common_popover";

export class ServiceCalendarCommonRenderer extends CalendarCommonRenderer {}
ServiceCalendarCommonRenderer.components = {
    ...CalendarCommonRenderer.components,
    Popover: ServiceCalendarCommonPopover,
};
ServiceCalendarCommonRenderer.eventTemplate = "calendar.ServiceCalendarCommonPopover.event";