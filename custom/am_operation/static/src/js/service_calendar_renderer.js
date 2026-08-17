/** @odoo-module **/

import { renderToString } from "@web/core/utils/render";
import { getColor } from "@web/views/calendar/colors";
import { patch } from "@web/core/utils/patch";
import { is24HourFormat } from "@web/core/l10n/dates";

import { CalendarRenderer } from "@web/views/calendar/calendar_renderer";
import { ServiceCalendarCommonRenderer } from "@am_operation/js/service_calendar_common_renderer";

export class ServiceCalendarRenderer extends CalendarRenderer {}
ServiceCalendarRenderer.components = {
    ...CalendarRenderer.components,
    day: ServiceCalendarCommonRenderer,
    week: ServiceCalendarCommonRenderer,
    month: ServiceCalendarCommonRenderer,
};

patch(ServiceCalendarCommonRenderer.prototype, "calendar_column_common_renderer", {
    setup() {
        this._super?.();
        this.state = {
            highlightedRecords: new Set(),
            mouseHoldTimer: null,
            holdDuration: 1000,
            slotsCache: new Map(),
            lastUpdateTime: 0,
            updateDebounceTime: 1000,
            pendingUpdate: null,
            isHighlightLocked: false,
            rosterPaintToken: 0,
            rosterPaintTimers: [],
        };

        this.onCalendarSidebarToggled = this.handleCalendarSidebarToggled.bind(this);
        window.addEventListener('am_operation:calendar_sidebar_toggled', this.onCalendarSidebarToggled);
        this.setupCalendarObserver();
        this.setupGlobalClickListener();
    },

    setupGlobalClickListener() {
        document.addEventListener('click', (event) => {
            const clickedEvent = event.target.closest('[data-event-id]');
            const isClickOnHighlightedEvent = clickedEvent &&
                this.state.highlightedRecords.has(parseInt(clickedEvent.dataset.eventId));

            if (!isClickOnHighlightedEvent && this.state.isHighlightLocked) {
                this.clearHighlight();
            }
        });
    },

    async setupCalendarObserver() {
        this.observer = new MutationObserver(() => this.debouncedUpdateCalendar());

        try {
            const calendarReady = await this.waitForCalendar();
            if (!calendarReady) {
                return;
            }

            const calendar = document.querySelector('.fc-resourceTimeGridDay-view');
            if (calendar) {
                this.observer.observe(calendar, {
                    childList: true,
                    subtree: true
                });
                this.setupCalendarResizeObserver(calendar);
                this.updateCalendarSlots();
            }
        } catch (error) {
            console.log(error);
        }
    },

    setupCalendarResizeObserver(calendar) {
        if (typeof ResizeObserver === "undefined") {
            return;
        }

        this.resizeObserver = new ResizeObserver(() => {
            this.debouncedUpdateCalendar(true);
        });
        this.resizeObserver.observe(calendar);

        const calendarContainer = document.querySelector('.o_calendar_container');
        if (calendarContainer) {
            this.resizeObserver.observe(calendarContainer);
        }
    },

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
    },

    willDestroy() {
        this._super?.();
        // Cleanup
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
        window.removeEventListener('am_operation:calendar_sidebar_toggled', this.onCalendarSidebarToggled);
        document.removeEventListener('click', this.clearHighlight.bind(this));
    },

    handleCalendarSidebarToggled() {
        this.scheduleForcedRosterRefresh();
    },

    scheduleForcedRosterRefresh() {
        [0, 120, 300, 700].forEach((delay) => {
            setTimeout(() => {
                requestAnimationFrame(() => {
                    requestAnimationFrame(() => this.updateCalendarSlots());
                });
            }, delay);
        });
    },

    async waitForCalendar(maxAttempts = 10) {
        let attempts = 0;

        for (let i = 0; i < maxAttempts; i++) {
            attempts++;
            const calendar = document.querySelector('.fc-resourceTimeGridDay-view');
            if (calendar) {
                return true;
            }
            await new Promise(resolve => setTimeout(resolve, 100));
        }

        return false;
    },

    async updateCalendarSlots() {
        const currentColumn = document.querySelector('.fc-resourceTimeGridDay-view .fc-time-grid-container');
        if (!currentColumn) {
            return;
        }

        const currentDate = this.props.model.data.range.start.toFormat('yyyy-MM-dd');
        if (this.state.isFetching) {
            return;
        }

        const employeeHeaders = this.getResourceHeaders();
        const employeeIds = employeeHeaders
            .reduce((validIds, header) => {
                const id = header.dataset.resourceId;
                if (id && id !== 'false') {
                    const numId = +id;
                    if (numId) validIds.push(numId);
                }
                return validIds;
            }, []);

        if (employeeIds.length === 0) {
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
        }
        finally {
            this.state.isFetching = false;
        }
    },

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

        // FullCalendar can still adjust resource columns after dense event layout.
        // Paint in a few post-layout passes so the last pass uses stable widths.
        scheduleTimer(0);
        scheduleTimer(150);
        scheduleTimer(400);
    },

    clearRosterPaintSchedule() {
        (this.state.rosterPaintTimers || []).forEach((timer) => clearTimeout(timer));
        this.state.rosterPaintTimers = [];
        this.state.rosterPaintToken += 1;
    },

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
    },

    applyRosterSlots(allSlots, employeeIds) {
        this.removeStaleRosterBackgrounds(employeeIds);
        employeeIds.forEach((empId) => {
            const slots = allSlots[String(empId)] || [];
            this.renderRosterHeaderAvailability(slots, empId);
            this.applySlotStyling(slots, empId);
        });
    },

    clearRosterBackgrounds() {
        document
            .querySelectorAll('.fc-slats [class^="bg-column-"], .fc-slats [class*=" bg-column-"]')
            .forEach((background) => background.remove());
    },

    removeStaleRosterBackgrounds(employeeIds) {
        const activeClasses = new Set(employeeIds.map((employeeId) => `bg-column-${employeeId}`));
        document
            .querySelectorAll('.fc-slats [class^="bg-column-"], .fc-slats [class*=" bg-column-"]')
            .forEach((background) => {
                const hasActiveEmployee = [...background.classList]
                    .some((className) => activeClasses.has(className));
                if (!hasActiveEmployee) {
                    background.remove();
                }
            });
    },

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
    },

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
                    .some((previousSlot) => previousSlot.label === slot.label);
            })
            .map((slot) => slot.label)
            .join(', ');
    },

    applySlotStyling(slots, employeeId) {
        try {
            const bgCells = document.querySelectorAll(`.fc-bg td.fc-day[data-resource-id="${employeeId}"]`);
            const bgCell = bgCells[0];
            if (!bgCell) {
                return;
            }
            const bgCellRect = bgCell.getBoundingClientRect();
            const timeSlots = document.querySelectorAll('.fc-slats tr[data-time]');

            timeSlots.forEach(timeSlot => {
                const cell = timeSlot.querySelector(`td.fc-widget-content`);
                if (cell) {
                    const cellRect = cell.getBoundingClientRect();
                    const backgroundLeft = bgCellRect.left - cellRect.left;
                    let bgDiv = cell.querySelector(`.bg-column-${employeeId}`);
                    if (!bgDiv) {
                        bgDiv = document.createElement('div');
                        bgDiv.className = `bg-column-${employeeId}`;
                        bgDiv.style.cssText = `
                            position: absolute;
                            top: 0;
                            height: 100%;
                            background-color: rgba(189, 189, 189, 0.35);
                            left: ${backgroundLeft}px;
                            width: ${bgCellRect.width}px;
                            z-index: 0;
                            pointer-events: none;
                        `;
                        cell.style.position = 'relative';
                        cell.appendChild(bgDiv);
                    } else {
                        bgDiv.style.left = `${backgroundLeft}px`;
                        bgDiv.style.width = `${bgCellRect.width}px`;
                        bgDiv.style.backgroundColor = 'rgba(189, 189, 189, 0.35)';
                    }
                }
            });

            slots.forEach(slot => {
                const startDateTime = luxon.DateTime.fromSQL(slot.start, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
                const endDateTime = luxon.DateTime.fromSQL(slot.end, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);

                const startHour = startDateTime.hour;
                const startMin = startDateTime.minute;
                const endHour = endDateTime.hour;
                const endMin = endDateTime.minute;

                timeSlots.forEach(timeSlot => {
                    const timeStr = timeSlot.getAttribute('data-time');
                    const [hour, minute] = timeStr.split(':').map(Number);

                    if (this.isTimeInRange(hour, minute, startHour, startMin, endHour, endMin)) {
                        const cell = timeSlot.querySelector(`td.fc-widget-content`);
                        const bgDiv = cell?.querySelector(`.bg-column-${employeeId}`);
                        if (bgDiv) {
                            bgDiv.style.backgroundColor = 'white';
                            bgDiv.style.borderTop = '';
                            bgDiv.style.borderBottom = '';
                        }
                    }
                });
            });
        } catch (error) {
            console.log(error);
        }
    },

    clearSlotsCache() {
        const cacheSize = this.state.slotsCache.size;
        this.state.slotsCache.clear();
    },

    isTimeInRange(hour, min, startHour, startMin, endHour, endMin) {
        const time = hour * 60 + min ;
        const start = startHour * 60 + startMin;
        const end = endHour * 60 + endMin;
        return time >= start && time < end;
    },

    onEventRender(info) {
        const { el, event } = info;
        el.dataset.eventId = event.id;
        el.classList.add("o_event", "py-0");
        const record = this.props.model.records[event.id];

        if (record) {
            el.addEventListener('mousedown', (e) => {
                e.preventDefault();
                this.handleMouseDown(record);
            });
            el.addEventListener('mouseup', () => this.handleMouseUp());
            el.addEventListener('mouseleave', () => this.handleMouseUp());

            const partner_name = record.rawRecord.partner_id[1] ? `\n${record.rawRecord.partner_id[1]}` : '';
            const membership = record.rawRecord.membership ? `\n${record.rawRecord.membership}` : '';
            const category_code = record.rawRecord.category_code ? `\n${record.rawRecord.category_code}` : '';
            const partner_mobile = record.rawRecord.partner_mobile ? `\n${record.rawRecord.partner_mobile}` : '';
            const equipment_names = record.rawRecord.equipment_names ? `\n${record.rawRecord.equipment_names}` : '';
            const calendar_msg = record.rawRecord.calendar_msg ? `\n${record.rawRecord.calendar_msg}` : '';
            const displayContent = `${partner_name}${membership}${category_code}${partner_mobile}${equipment_names}${calendar_msg}`;
            const injectedContentStr = renderToString(this.constructor.eventTemplate, {
                ...record,
                startTime: this.getStartTime(record),
                endTime: this.getEndTime(record),
                title: displayContent,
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
    },

    getEndTime(record) {
        const timeFormat = is24HourFormat() ? "HH:mm" : "hh:mm a";
        return record.end.toFormat(timeFormat);
    },

    handleMouseDown(record) {
        if (!this.state.isHighlightLocked) {
            this.state.mouseHoldTimer = setTimeout(() => {
                this.onRecordMouseDown(record);
            }, this.state.holdDuration);
        }
    },

    handleMouseUp() {
        if (this.state.mouseHoldTimer) {
            clearTimeout(this.state.mouseHoldTimer);
            this.state.mouseHoldTimer = null;
        }
    },

    clearHighlight() {
        if (this.state.highlightedRecords.size > 0) {
            this.state.highlightedRecords.forEach(recordId => {
                const el = document.querySelector(`[data-event-id="${recordId}"]`);
                if (el) {
                    el.classList.remove('o_cw_custom_highlight', 'highlighted');
                }
            });
            this.state.highlightedRecords.clear();
            this.state.isHighlightLocked = false;
        }
    },

    async onRecordMouseDown(record) {
        if (!record || !record.rawRecord.partner_id) return;
        try {
            const linkedRecords = await this.env.services.orm.call(
                'service.booking',
                'get_partner_bookings',
                [record.id]
            );

            this.clearHighlight();
            this.state.highlightedRecords = new Set(linkedRecords);
            this.state.isHighlightLocked = true;

            linkedRecords.forEach(id => {
                const el = document.querySelector(`[data-event-id="${id}"]`);
                if (el) {
                    el.classList.add('o_cw_custom_highlight', 'highlighted');
                }
            });
        } catch (error) {
            console.error('Error:', error);
        }
    }
});
