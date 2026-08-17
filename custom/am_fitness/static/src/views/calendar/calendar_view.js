/** @odoo-module **/

import { registry } from "@web/core/registry";
import { calendarView } from "@web/views/calendar/calendar_view";
import { ClassScheduleRenderer } from "./class_schedule_renderer";
import { ClassScheduleCalendarModel } from "./class_schedule_calendar_model";
import { ClassScheduleCalendarController } from "./class_schedule_calendar_controller";

export const classScheduleView = {
    ...calendarView,
    Model: ClassScheduleCalendarModel,
     Controller: ClassScheduleCalendarController,
    Renderer: ClassScheduleRenderer,
};

registry.category("views").add("class_schedule_calendar", classScheduleView);