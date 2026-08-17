/** @odoo-module **/

import { registry } from "@web/core/registry";
import { calendarView } from "@web/views/calendar/calendar_view";
import { ServiceCalendarModel } from "@am_operation/js/service_calendar_model";
import { ServiceCalendarRenderer } from "@am_operation/js/service_calendar_renderer";
import { CustomCalendarController } from "./custom_calendar_controller";

export const serviceCalendarView = {
    ...calendarView,
    Model: ServiceCalendarModel,
    Controller: CustomCalendarController,
    Renderer: ServiceCalendarRenderer,
};

registry.category("views").add("service_calendar", serviceCalendarView);
