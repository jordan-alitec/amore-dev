/** @odoo-module **/

import { registry } from "@web/core/registry";
import { calendarView } from "@web/views/calendar/calendar_view";
import { CalendarRenderer } from "@web/views/calendar/calendar_renderer";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { renderToString } from "@web/core/utils/render";
import { getColor } from "@web/views/calendar/colors";
import { is24HourFormat } from "@web/core/l10n/dates";

export class ClassAttendanceCalendarCommonRenderer extends CalendarCommonRenderer { }
ClassAttendanceCalendarCommonRenderer.eventTemplate = "am_business_report.ClassAttendanceCalendarEvent";

// Override onEventRender to inject custom content
const originalOnEventRender = ClassAttendanceCalendarCommonRenderer.prototype.onEventRender;
ClassAttendanceCalendarCommonRenderer.prototype.onEventRender = function (info) {
    const { el, event } = info;
    el.dataset.eventId = event.id;
    el.classList.add("o_event", "py-0");
    const record = this.props.model.records[event.id];

    if (record) {
        // Build custom title with attendance counts
        const className = record.rawRecord.class_id ? record.rawRecord.class_id[1] : '';
        const instructorName = record.rawRecord.instructor_name || '';
        const attendanceCount = record.rawRecord.attendance_count || 0;
        const wk1 = record.rawRecord.attendance_wk_1 || 0;
        const wk2 = record.rawRecord.attendance_wk_2 || 0;
        const wk3 = record.rawRecord.attendance_wk_3 || 0;
        const wk4 = record.rawRecord.attendance_wk_4 || 0;

        const injectedContentStr = renderToString(this.constructor.eventTemplate, {
            ...record,
            startTime: this.getStartTime(record),
            className,
            instructorName,
            attendanceCount,
            wk1,
            wk2,
            wk3,
            wk4,
        });
        const domParser = new DOMParser();
        const { children } = domParser.parseFromString(injectedContentStr, "text/html").body;
        el.querySelector(".fc-content").replaceWith(...children);

        const color = getColor(record.colorIndex);
        // Use fixed background color for class attendance calendar
        el.style.backgroundColor = '#4f8f00';

        if (record.isHatched) {
            el.classList.add("o_event_hatched");
        }
        if (record.isStriked) {
            el.classList.add("o_event_striked");
        }
    }

    if (!el.querySelector(".fc-bg")) {
        const bg = document.createElement("div");
        bg.classList.add("fc-bg");
        el.appendChild(bg);
    }
};

import { ClassAttendanceCalendarController } from "@am_business_report/js/class_attendance_calendar_controller";

export class ClassAttendanceCalendarRenderer extends CalendarRenderer { }
ClassAttendanceCalendarRenderer.components = {
    ...CalendarRenderer.components,
    day: ClassAttendanceCalendarCommonRenderer,
    week: ClassAttendanceCalendarCommonRenderer,
    month: ClassAttendanceCalendarCommonRenderer,
};

export const classAttendanceCalendarView = {
    ...calendarView,
    Controller: ClassAttendanceCalendarController,
    Renderer: ClassAttendanceCalendarRenderer,
};

ClassAttendanceCalendarController.template = "am_business_report.ClassAttendanceCalendarController";

registry.category("views").add("class_attendance_calendar", classAttendanceCalendarView);
