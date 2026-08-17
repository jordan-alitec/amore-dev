/** @odoo-module **/

import { renderToString } from "@web/core/utils/render";
import { is24HourFormat } from "@web/core/l10n/dates";
import { getColor } from "@web/views/calendar/colors";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { ClassScheduleCommonPopover } from "./class_schedule_common_popover";

import { useService } from "@web/core/utils/hooks";

export class ClassScheduleCommonRenderer extends CalendarCommonRenderer {
    get options() {
        const options = super.options;
        options.droppable = false;
        options.editable = false;
        options.eventStartEditable = false;
        options.eventDurationEditable = false;
        options.eventResizableFromStart = false;
        options.eventResourceEditable = false;
        options.selectable = false;
        options.selectMirror = false;
        options.eventAllow = () => false;
        const ctx = this.env?.searchModel?.context || {};
        const businessHourStart = this.props.model.businessHourStart ?? ctx.hour_start;
        const businessHourEnd = this.props.model.businessHourEnd ?? ctx.hour_end;
        if (businessHourStart !== undefined && businessHourStart !== null) {
            const min = `${parseInt(businessHourStart)}:00:00`;
            options.slotMinTime = min;
            options.minTime = min; // compatibility with other patches
        }
        if (businessHourEnd !== undefined && businessHourEnd !== null) {
            const max = `${parseInt(businessHourEnd) + 1}:00:00`;
            options.slotMaxTime = max;
            options.maxTime = max; // compatibility with other patches
        }

        // Apply slot duration from context if provided, else default 30 minutes
        const slotDur = ctx.calendar_slot_duration || '00:30:00';
        options.slotDuration = slotDur;
        options.slotLabelInterval = slotDur;
        // Also set label format similar to am_operation common renderer
        options.slotLabelFormat = [{
            hour: "numeric",
            minute: '2-digit',
            hour12: true,
        }];
        // Force time axis labels to show minutes and uppercase meridiem, e.g., 10:00 AM
        options.slotLabelContent = (arg) => {
            try {
                const dt = luxon.DateTime.fromJSDate(arg.date);
                // Use single 'h' to avoid leading zero, and uppercase meridiem
                const label = dt.toFormat('h:mm a').replace(/am|pm/, (m) => m.toUpperCase());

                return { text: label };
            } catch (_e) {
                return { text: '' };
            }
        };
        return options;
    }
    getEndTime(record) {
        const timeFormat = is24HourFormat() ? "HH:mm" : "hh:mm a";
        return record.end.toFormat(timeFormat);
    }

    onEventRender(info) {
        const { el, event } = info;
        el.dataset.eventId = event.id;
        el.classList.add("o_event", "py-0");
        const record = this.props.model.records[event.id];

        if (record) {
            const class_name = record.rawRecord.class_id?.[1] ? `\n${record.rawRecord.class_id[1]}` : '';
            const instructor_name = record.rawRecord.replacement_instructor_id?.[1] ? `\n${record.rawRecord.replacement_instructor_id[1]}` : `\n${record.rawRecord.instructor_id[1]}`;
         
            const displayContent = `${class_name}${instructor_name}`;
            const injectedContentStr = renderToString(this.constructor.eventTemplate, {
                ...record,
                startTime: this.getStartTime(record),
                endTime: this.getEndTime(record),
                title: displayContent,
                booked_slot: record.rawRecord.booked_slot,
                class_limit: record.rawRecord.class_limit,
            });

            const domParser = new DOMParser();
            const { children } = domParser.parseFromString(injectedContentStr, "text/html").body;
            el.querySelector(".fc-content").replaceWith(...children);

            const color = getColor(record.colorIndex);
            if (typeof color === "string") {
                el.style.backgroundColor = color;
            } else if (typeof color === "number") {
                el.classList.add(`o_calendar_color_${color}`);
            } else {
                el.classList.add("o_calendar_color_0");
            }
        }

        if (!el.querySelector(".fc-bg")) {
            const bg = document.createElement("div");
            bg.classList.add("fc-bg");
            el.appendChild(bg);
        }
    }

    async onViewBookings(ev, record) {
        ev.preventDefault();
        const scheduleId = record.id;

        this.actionService.doAction({
            type: 'ir.actions.act_window',
            name: 'Class Bookings',
            res_model: 'class.booking',
            views: [[false, 'kanban']],
            target: 'current',
            domain: [['class_schedule_id', '=', scheduleId]],
            context: {
                default_class_schedule_id: scheduleId,
            },
        });
    }
}

ClassScheduleCommonRenderer.components = {
    Popover: ClassScheduleCommonPopover,
};
ClassScheduleCommonRenderer.template = "web.CalendarCommonRenderer";
ClassScheduleCommonRenderer.eventTemplate = "class_schedule.CalendarCommonRenderer.event";
