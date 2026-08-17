/** @odoo-module **/

import { renderToString } from "@web/core/utils/render";
import { is24HourFormat } from "@web/core/l10n/dates";
import { getColor } from "@web/views/calendar/colors";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { TrainerCommonPopover } from "./trainer_common_popover";

export class TrainerCommonRenderer extends CalendarCommonRenderer {
    setup() {
        super.setup();
        this.state = {
            slotsCache: new Map(),
            lastUpdateTime: 0,
            updateDebounceTime: 1000,
            pendingUpdate: null,
            isFetching: false,
            rosterPaintToken: 0,
            rosterPaintTimers: [],
        };
        this.onCalendarSidebarToggled = this.handleCalendarSidebarToggled.bind(this);
        window.addEventListener("am_operation:calendar_sidebar_toggled", this.onCalendarSidebarToggled);
        this.setupCalendarObserver();
    }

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

    isEventDraggable(eventId) {
        const record = this.props.model.records[eventId];
        return !["complete", "cancelled"].includes(record?.rawRecord?.state);
    }

    async setupCalendarObserver() {
        this.observer = new MutationObserver(this.debouncedUpdateCalendar.bind(this));
        const calendarReady = await this.waitForCalendar();
        if (!calendarReady) {
            return;
        }
        const calendar = document.querySelector('.fc-resourceTimeGridDay-view');
        if (calendar) {
            this.observer.observe(calendar, {
                childList: true,
                subtree: true,
            });
            this.setupCalendarResizeObserver(calendar);
            this.updateCalendarSlots();
        }
    }

    setupCalendarResizeObserver(calendar) {
        if (typeof ResizeObserver === "undefined") {
            return;
        }

        this.resizeObserver = new ResizeObserver(() => {
            this.debouncedUpdateCalendar(true);
        });
        this.resizeObserver.observe(calendar);

        const calendarContainer = document.querySelector(".o_calendar_container");
        if (calendarContainer) {
            this.resizeObserver.observe(calendarContainer);
        }
    }

    willDestroy() {
        super.willDestroy();
        if (this.state.pendingUpdate) {
            clearTimeout(this.state.pendingUpdate);
        }
        this.clearRosterPaintSchedule();
        if (this.observer) {
            this.observer.disconnect();
        }
        if (this.resizeObserver) {
            this.resizeObserver.disconnect();
        }
        window.removeEventListener("am_operation:calendar_sidebar_toggled", this.onCalendarSidebarToggled);
    }

    async waitForCalendar(maxAttempts = 10) {
        for (let i = 0; i < maxAttempts; i++) {
            const calendar = document.querySelector('.fc-resourceTimeGridDay-view');
            if (calendar) {
                return true;
            }
            await new Promise((resolve) => setTimeout(resolve, 100));
        }
        return false;
    }

    handleCalendarSidebarToggled() {
        this.scheduleForcedRosterRefresh();
    }

    scheduleForcedRosterRefresh() {
        [0, 120, 300, 700].forEach((delay) => {
            setTimeout(() => {
                requestAnimationFrame(() => {
                    requestAnimationFrame(() => this.updateCalendarSlots());
                });
            }, delay);
        });
    }

    debouncedUpdateCalendar(force = false) {
        if (this.state.pendingUpdate) {
            clearTimeout(this.state.pendingUpdate);
        }
        this.state.pendingUpdate = setTimeout(() => {
            const now = Date.now();
            if (force || now - this.state.lastUpdateTime >= this.state.updateDebounceTime) {
                this.state.lastUpdateTime = now;
                this.updateCalendarSlots();
            }
            this.state.pendingUpdate = null;
        }, 250);
    }

    async updateCalendarSlots() {
        const currentColumn = document.querySelector('.fc-resourceTimeGridDay-view .fc-time-grid-container');
        if (!currentColumn) {
            return;
        }

        const currentDate = this.props.model.data.range.start.toFormat('yyyy-MM-dd');
        if (this.state.isFetching) {
            return;
        }

        const employeeIds = this.getResourceHeaders().reduce((validIds, header) => {
            const id = header.dataset.resourceId;
            if (id && id !== 'false') {
                const numId = +id;
                if (numId) {
                    validIds.push(numId);
                }
            }
            return validIds;
        }, []);

        if (!employeeIds.length) {
            return;
        }

        const cacheKey = `date-${currentDate}-${employeeIds.join(",")}`;
        if (this.state.slotsCache.has(cacheKey)) {
            this.scheduleRosterSlotsPaint(this.state.slotsCache.get(cacheKey), employeeIds);
            return;
        }

        try {
            this.state.isFetching = true;
            const allSlots = await this.env.services.orm.call(
                'employee.calendar.available',
                'get_available_slots',
                [employeeIds, currentDate]
            );
            this.state.slotsCache.set(cacheKey, allSlots);
            this.scheduleRosterSlotsPaint(allSlots, employeeIds);
        } catch (error) {
            console.log('Error fetching slots:', error);
        } finally {
            this.state.isFetching = false;
        }
    }

    scheduleRosterSlotsPaint(allSlots, employeeIds) {
        this.clearRosterPaintSchedule();
        const paintToken = ++this.state.rosterPaintToken;
        const paintIfCurrent = () => {
            if (paintToken !== this.state.rosterPaintToken) {
                return;
            }
            this.applyRosterSlots(allSlots, employeeIds);
        };
        const scheduleTimer = (delay) => {
            const timer = setTimeout(() => {
                requestAnimationFrame(() => requestAnimationFrame(paintIfCurrent));
            }, delay);
            this.state.rosterPaintTimers.push(timer);
        };

        [0, 120, 300].forEach(scheduleTimer);
    }

    clearRosterPaintSchedule() {
        for (const timer of this.state.rosterPaintTimers) {
            clearTimeout(timer);
        }
        this.state.rosterPaintTimers = [];
    }

    applyRosterSlots(allSlots, employeeIds) {
        employeeIds.forEach((empId) => {
            const slots = allSlots[String(empId)] || [];
            this.renderRosterHeaderAvailability(slots, empId);
            this.applySlotStyling(slots, empId);
        });
    }

    getResourceHeaders() {
        const selectors = [
            '.fc-resource-cell[data-resource-id]',
            '.fc-col-header-cell[data-resource-id]',
            '.fc-head [data-resource-id]',
        ];
        const seen = new Set();
        return selectors
            .flatMap((selector) => [...document.querySelectorAll(selector)])
            .filter((header) => {
                const resourceId = header.dataset.resourceId;
                if (!resourceId || seen.has(resourceId)) {
                    return false;
                }
                seen.add(resourceId);
                return true;
            });
    }

    renderRosterHeaderAvailability(slots, employeeId) {
        const header = this.getResourceHeaders()
            .find((resourceHeader) => resourceHeader.dataset.resourceId === String(employeeId));
        if (!header) {
            return;
        }

        let availabilityLabel = header.querySelector('.o_service_calendar_availability_time');
        if (!availabilityLabel) {
            availabilityLabel = document.createElement('div');
            availabilityLabel.className = 'o_service_calendar_availability_time';
            header.appendChild(availabilityLabel);
        }

        const availabilityText = this.formatRosterSlotsForHeader(slots);
        if (availabilityLabel.textContent !== availabilityText) {
            availabilityLabel.textContent = availabilityText;
        }
    }

    formatRosterSlotsForHeader(slots) {
        if (!slots.length) {
            return '';
        }

        const timeFormat = is24HourFormat() ? 'HH:mm' : 'hh:mm a';
        return slots
            .map((slot) => {
                const startDateTime = luxon.DateTime.fromSQL(slot.start, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
                const endDateTime = luxon.DateTime.fromSQL(slot.end, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
                return {
                    startDateTime,
                    endDateTime,
                    label: `${startDateTime.toFormat(timeFormat)} - ${endDateTime.toFormat(timeFormat)}`,
                };
            })
            .sort((first, second) => first.startDateTime.toMillis() - second.startDateTime.toMillis())
            .filter((slot, index, sortedSlots) => {
                return !sortedSlots
                    .slice(0, index)
                    .some((existingSlot) => existingSlot.label === slot.label);
            })
            .map((slot) => slot.label)
            .join(', ');
    }

    applySlotStyling(slots, employeeId) {
        const bgCells = document.querySelectorAll(`.fc-bg td.fc-day[data-resource-id="${employeeId}"]`);
        const timeSlots = document.querySelectorAll('.fc-slats tr[data-time]');
        if (!bgCells.length || !timeSlots.length) {
            return;
        }

        timeSlots.forEach((timeSlot) => {
            const cell = timeSlot.querySelector(`td.fc-widget-content`);
            if (cell && !cell.querySelector(`.bg-column-${employeeId}`)) {
                const bgDiv = document.createElement('div');
                bgDiv.className = `bg-column-${employeeId}`;
                bgDiv.style.cssText = `
                    position: absolute;
                    top: 0;
                    height: 100%;
                    background-color: #bdbdbd;
                    left: ${bgCells[0]?.offsetLeft}px;
                    width: ${bgCells[0]?.offsetWidth}px;
                    z-index: 0;
                `;
                cell.style.position = 'relative';
                cell.appendChild(bgDiv);
            }
        });

        slots.forEach((slot) => {
            const startDateTime = luxon.DateTime.fromSQL(slot.start, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
            const endDateTime = luxon.DateTime.fromSQL(slot.end, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
            const startHour = startDateTime.hour;
            const startMin = startDateTime.minute;
            const endHour = endDateTime.hour;
            const endMin = endDateTime.minute;

            timeSlots.forEach((timeSlot) => {
                const timeStr = timeSlot.getAttribute('data-time');
                const [hour, minute] = timeStr.split(':').map(Number);
                if (this.isTimeInRange(hour, minute, startHour, startMin, endHour, endMin)) {
                    const cell = timeSlot.querySelector(`td.fc-widget-content`);
                    const bgDiv = cell?.querySelector(`.bg-column-${employeeId}`);
                    if (bgDiv) {
                        bgDiv.style.backgroundColor = 'white';
                    }
                }
            });
        });
    }

    isTimeInRange(hour, min, startHour, startMin, endHour, endMin) {
        const time = hour * 60 + min;
        const start = startHour * 60 + startMin;
        const end = endHour * 60 + endMin;
        return time >= start && time < end;
    }
    
    getEndTime(record) {
        return record.end.toFormat("hh:mm a");
    }
    

    onEventRender(info) {
        const { el, event } = info;
        el.dataset.eventId = event.id;
        el.classList.add("o_event", "py-0");
        const record = this.props.model.records[event.id];

        if (record) {
            const partner_name = record.rawRecord.partner_id?.[1] ? `${record.rawRecord.partner_id[1]}` : '';
            const member_name = record.rawRecord.member_name ? `\n${record.rawRecord.member_name}` : '';
            const membership = record.rawRecord.membership ? `\n${record.rawRecord.membership}` : '';
            const mobile = record.rawRecord.mobile ? `\n${record.rawRecord.mobile}` : '';
            const trainer = record.rawRecord.trainer_id?.[1] ? `${record.rawRecord.trainer_id[1]}` : '';
            const displayContent = `${member_name}${membership}${mobile}`;

            const injectedContentStr = renderToString(this.constructor.eventTemplate, {
                ...record,
                startTime: record.start.toFormat("hh:mm a"),
                endTime: record.end.toFormat("hh:mm a"),
                trainer: trainer,
                title: displayContent,
            });

            const domParser = new DOMParser();
            const { children } = domParser.parseFromString(injectedContentStr, "text/html").body;

            const fcContent = el.querySelector(".fc-content");
            if (fcContent) {
                fcContent.replaceWith(...children);
            } else {
                el.innerHTML = '';
                el.append(...children);
            }

            const color = getColor(record.colorIndex);
            if (typeof color === "string") {
                el.style.backgroundColor = color;
            } else if (typeof color === "number") {
                el.classList.add(`o_calendar_color_pt_${color}`);
            } else {
                el.classList.add("o_calendar_color_pt_0");
            }

            if (!this.isEventDraggable(event.id)) {
                el.classList.add("o_pt_calendar_event_locked");
            }
        }

        if (!el.querySelector(".fc-bg")) {
            const bg = document.createElement("div");
            bg.classList.add("fc-bg");
            el.appendChild(bg);
        }
    }

    onEventDrop(info) {
        if (!this.isEventDraggable(info.event.id)) {
            info.revert();
            return;
        }
        super.onEventDrop(info);
    }

    onEventResize(info) {
        if (!this.isEventDraggable(info.event.id)) {
            info.revert();
            return;
        }
        super.onEventResize(info);
    }
}

TrainerCommonRenderer.components = {
    ...CalendarCommonRenderer.components,
    Popover: TrainerCommonPopover,
};
TrainerCommonRenderer.template = "web.CalendarCommonRenderer";
TrainerCommonRenderer.eventTemplate = "trainer_booking.TrainerCalendarRenderer.event";
