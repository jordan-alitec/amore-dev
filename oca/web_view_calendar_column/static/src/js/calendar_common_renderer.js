/** @odoo-module **/

import { is24HourFormat } from "@web/core/l10n/dates";
import { localization } from "@web/core/l10n/localization";

import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { getColor } from "@web/views/calendar/colors";
import { patch } from "@web/core/utils/patch";

const SCALE_TO_HEADER_FORMAT = {
    day: "DDD",
    week: "EEE d",
    month: "EEEE",
};
const SHORT_SCALE_TO_HEADER_FORMAT = {
    ...SCALE_TO_HEADER_FORMAT,
    day: "D",
    month: "EEE",
};
const HOUR_FORMATS = {
    12: {
        hour: "numeric",
        minute: "2-digit",
        omitZeroMinute: true,
        meridiem: "short",
    },
    24: {
        hour: "numeric",
        minute: "2-digit",
        hour12: false,
    },
};

const SCALE_TO_FC_VIEW = {
    day: "timeGridDay",
    week: "timeGridWeek",
    month: "dayGridMonth",
};

patch(CalendarCommonRenderer.prototype, "calendar_column_common_renderer", {
//    getFullCalendarEvents() {
//        const standardEvents = Object.values(this.props.model.records).map(record =>
//            this.convertRecordToEvent(record)
//        ).flat();
//
//        const availabilityEvents = [];
//        if (this.props.model.therapistAvailability) {
//            for (const events of this.props.model.therapistAvailability.values()) {
//                availabilityEvents.push(...events);
//            }
//        }
//
//        return [...standardEvents, ...availabilityEvents];
//    },

//    onEventClick(info) {
//        if (info.event.display === 'background' || !info.event.id) {
//            return;
//        }
//
//        const record = this.props.model.records[info.event.id];
//        if (!record) {
//            return;
//        }
//        this.click(info);
//    },
//
//    get events() {
//        return this.getFullCalendarEvents();
//    },
//
//    onClick(info) {
//        if (info.event.display === 'background') {
//            return;
//        }
//        this.openPopover(info.el, this.props.model.records[info.event.id]);
//        this.highlightEvent(info.event, "o_cw_custom_highlight");
//    },
//
//    openPopover(target, record) {
//        if (!record) {
//            return;
//        }
//        const color = getColor(record.colorIndex);
//        this.popover.open(
//            target,
//            this.getPopoverProps(record),
//            `o_cw_popover o_calendar_color_${typeof color === "number" ? color : 0}`
//        );
//    },

    get options() {
        var options = this._super(...arguments);
        options['defaultView'] = !this.props.model.fieldColumnExt || this.props.model.scale != 'day' ? SCALE_TO_FC_VIEW[this.props.model.scale]  : "resourceTimeGridDay"
        options['plugins'] = this.fetchPlugins()
        if(this.props.model.scale == 'day'){
            if(this.props.model.businessHourStart){
                options['minTime'] = this.fetchMinTime();
            }
            if(this.props.model.businessHourEnd){
                options['maxTime'] = this.fetchMaxTime();
            }
        }
        if (this.props.model.meta.fieldNames.includes('membership') && this.props.model.meta.fieldNames.includes('therapist_id')) {
            options['slotDuration'] = '00:15:00'
            options['slotLabelInterval'] = '00:15:00'
            options['slotLabelFormat'] = {
                hour: "numeric",
                minute: '2-digit',
                hour12: true,
            }
        }

        if (this.props.model.meta.fieldNames.includes('membership') && this.props.model.meta.fieldNames.includes('trainer_id')) {
            options['slotDuration'] = '00:15:00'
            options['slotLabelInterval'] = '00:15:00'
            options['slotLabelFormat'] = {
                hour: "numeric",
                minute: '2-digit',
                hour12: true,
            }
        }
        options['resources'] = this.props.model.resources
        options['schedulerLicenseKey'] = 'GPL-My-Project-Is-Open-Source'
//        options['events'] = (fetchInfo, successCallback, failureCallback) => {
//            try {
//                const events = this.getFullCalendarEvents();
//                successCallback(events);
//            } catch (error) {
//                console.error("Error fetching events:", error);
//                failureCallback(error);
//            }
//        };
//        options['eventDidMount'] = (info) => {
//            this.calendar?.getApi()?.refetchEvents();
//        };

        return options;
    },

    fetchPlugins(){
        if(!this.props.model.fieldColumnExt){
            return ["dayGrid", "interaction", "timeGrid", "luxon"]
        }
        return ["dayGrid", "interaction", "timeGrid", "luxon","resourceTimeGrid"]
    },

    fetchMinTime(){
//        can apply custom complex logic in future to make this dynamic
        return this.props.model.businessHourStart + ':00:00';
    },

    fetchMaxTime(){
//        can apply custom complex logic in future to make this dynamic
        return (parseInt(this.props.model.businessHourEnd) + 1).toString() + ':00:00';
    },

    fcEventToRecord(event) {
        const res = this._super(...arguments);

        if (event.resource && event.resource._resource && event.resource._resource.id){
            var value = event.resource._resource.id;
            if (this.props.model.fields[this.props.model.fieldColumnExt].type === 'many2one'){
                value = parseInt(value);
            }
            res[this.props.model.fieldColumnExt] = value;
        }
        return res;
    },

    convertRecordToEvent(record) {
        const baseEvent = {
            id: record.id,
            title: record.title,
            start: record.start.toISO(),
            end: record.end.toISO(),
            allDay: record.isAllDay,
            resourceId: _.isArray(record.rawRecord[this.props.model.fieldColumnExt])
                ? record.rawRecord[this.props.model.fieldColumnExt][0]
                : record.rawRecord[this.props.model.fieldColumnExt],
        };
        return baseEvent;
    }

})
