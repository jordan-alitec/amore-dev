/** @odoo-module **/

import { ActionSwiper } from "@web/core/action_swiper/action_swiper";
import { CalendarRenderer } from "@web/views/calendar/calendar_renderer";
import { ClassScheduleCommonRenderer } from "./calendar_common/class_schedule_common_renderer";

export class ClassScheduleRenderer extends CalendarRenderer {
 setup() {
        super.setup();
    }

    get options() {
        const options = super.options;

        options.dayMaxEvents = false;
        options.eventDidMount = this.eventDidMount.bind(this);

        // Disable event dragging and resizing to prevent direct editing
        options.editable = false;
        options.eventStartEditable = false;
        options.eventDurationEditable = false;
        options.eventResizableFromStart = false;
        options.selectable = false;
        options.selectMirror = false;
        options.eventAllow = () => false;

        if (this.props.model.resources) {
            options.resources = this.props.model.resources;
        }

        const ctx = this.env?.searchModel?.context || {};
        const businessHourStart = this.props.model.businessHourStart ?? ctx.hour_start;
        const businessHourEnd = this.props.model.businessHourEnd ?? ctx.hour_end;
        if (businessHourStart !== undefined && businessHourStart !== null) {
            options.slotMinTime = `${parseInt(businessHourStart)}:00:00`;
        }
        if (businessHourEnd !== undefined && businessHourEnd !== null) {
            options.slotMaxTime = `${parseInt(businessHourEnd) + 1}:00:00`;
        }

        // Apply slot duration from context if provided; fallback to 30 minutes
        const slotDuration = ctx.calendar_slot_duration || '00:30:00';
        options.slotDuration = slotDuration;
        options.slotLabelInterval = slotDuration;
        options.slotLabelFormat = {
            hour: "numeric",
            minute: '2-digit',
            hour12: true,
            meridiem: 'short',
            omitZeroMinute: false,
        };

        // Enforce uppercase AM/PM with a space (e.g., 10:00 AM)
        options.slotLabelContent = (arg) => {
            try {
                const dt = luxon.DateTime.fromJSDate(arg.date);
                const label = dt.toFormat('h:mm a').replace(/am|pm/, (m) => m.toUpperCase());
                return { text: label };
            } catch (_e) {
                return { text: '' };
            }
        };

        options.plugins = this.fetchPlugins();
        options.schedulerLicenseKey = 'GPL-My-Project-Is-Open-Source';

        return options;
    }

    fetchPlugins() {
        // Disable interaction plugin to prevent drag-and-drop
        return ["dayGrid", "timeGrid", "luxon", "resourceTimeGrid"];
    }
}
ClassScheduleRenderer.components = {
    ...CalendarRenderer.components,
    day: ClassScheduleCommonRenderer,
    week: ClassScheduleCommonRenderer,
    month: ClassScheduleCommonRenderer,
};
