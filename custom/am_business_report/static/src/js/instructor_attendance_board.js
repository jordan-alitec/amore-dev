/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, useState, onWillStart } from "@odoo/owl";
import { formatDateTime, deserializeDateTime } from "@web/core/l10n/dates";
import { session } from "@web/session";

export class InstructorAttendanceBoard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.state = useState({
            branches: [],
            selectedBranchId: null,
            instructors: [],
            selectedInstructorId: null,
            // Start of the currently displayed week (YYYY-MM-DD, Sunday)
            currentWeekStart: moment().startOf("week").format("YYYY-MM-DD"),
            days: [],
            sessionsByDate: {}, // { 'YYYY-MM-DD': [session, ...] }
            showCalendar: false, // Whether calendar picker is visible
            calendarMonth: moment().format("YYYY-MM"), // Current month for calendar view
            calendarDaysCache: null, // Cache for calendar days to avoid recalculation
            calendarDaysCacheKey: null, // Key to invalidate cache
        });

        onWillStart(async () => {
            await this.loadBranches();
            await this.loadInstructors();
            await this.loadData();
        });
    }

    get weekLabel() {
        const start = moment(this.state.currentWeekStart);
        const end = start.clone().add(6, "days");
        return `${start.format("DD MMM YYYY")} - ${end.format("DD MMM YYYY")}`;
    }

    async loadBranches() {
        const branches = await this.orm.searchRead(
            "res.company",
            [],
            ["id", "name"],
            { order: "name" }
        );
        this.state.branches = branches;
    }

    async loadInstructors() {
        // Get all instructors (simpler approach)
        const instructors = await this.orm.searchRead(
            "hr.employee",
            [["job_id.name", "ilike", "instructor"]],
            ["id", "name"],
            { order: "name", limit: 1000 }
        );
        this.state.instructors = instructors;
    }

    async loadData() {
        if (this._loadingData) {
            return;
        }
        this._loadingData = true;

        try {
            const startOfGrid = moment(this.state.currentWeekStart).startOf("week");
            const endOfGrid = startOfGrid.clone().add(6, "days");

            // Build days array for the week
            const days = [];
            const cursor = startOfGrid.clone();
            while (cursor.isSameOrBefore(endOfGrid, "day")) {
                days.push({
                    date: cursor.format("YYYY-MM-DD"),
                    day: cursor.date(),
                    isCurrentMonth: true,
                    weekday: cursor.day(), // 0-6
                });
                cursor.add(1, "day");
            }
            this.state.days = days;

            // Fetch attendance sessions for this period
            const domain = [
                ["class_date", ">=", startOfGrid.format("YYYY-MM-DD")],
                ["class_date", "<=", endOfGrid.format("YYYY-MM-DD")],
            ];

            // Filter by branch if selected
            if (this.state.selectedBranchId) {
                domain.push(["company_id", "=", this.state.selectedBranchId]);
            }

            // Filter: only show completed classes OR past incomplete classes
            // We'll filter this in JavaScript after fetching, as nested domain operators are problematic
            // For now, fetch all classes in the date range and filter client-side
            const now = moment().format("YYYY-MM-DD HH:mm:ss");
            
            if (this.state.selectedInstructorId) {
                domain.push("|");
                domain.push(["instructor_id", "=", this.state.selectedInstructorId]);
                domain.push(["replacement_instructor_id", "=", this.state.selectedInstructorId]);
            }

            const allSessions = await this.orm.searchRead(
                "business.report.instructor.attendance",
                domain,
                [
                    "class_date",
                    "class_id",
                    "class_schedule_id",
                    "instructor_name",
                    "instructor_id",
                    "attendance_count",
                    "company_id",
                    "start_datetime",
                    "class_limit",
                    "instructor_attendance_id",
                    "replacement_instructor_id",
                    "state",
                ],
                { order: "class_date, start_datetime" }
            );

            // Filter: only show completed classes OR past incomplete classes
            const nowMoment = moment();
            const sessions = allSessions.filter(s => {
                // Show if completed
                if (s.state === 'completed') {
                    return true;
                }
                // Show if not completed AND past
                if (s.start_datetime) {
                    const startMoment = moment(s.start_datetime);
                    return startMoment.isBefore(nowMoment);
                }
                return false;
            });

            const sessionsByDate = {};
            for (const s of sessions) {
                const key = s.class_date;
                if (!sessionsByDate[key]) {
                    sessionsByDate[key] = [];
                }
                sessionsByDate[key].push(s);
            }
            this.state.sessionsByDate = sessionsByDate;
        } finally {
            this._loadingData = false;
        }
    }

    get weeks() {
        // Single-week view: one row containing the 7 days of the current week
        return [this.state.days];
    }

    getWeekdayLabel(idx) {
        return moment().day(idx).format("ddd").toUpperCase();
    }

    getSessionsFor(day) {
        return this.state.sessionsByDate[day.date] || [];
    }

    formatDayDate(dateString) {
        if (!dateString) {
            return "";
        }
        return moment(dateString).format("DD MMM YYYY").toUpperCase();
    }

    getSessionTime(session) {
        if (!session.start_datetime) {
            return "";
        }
        try {
            const dt = deserializeDateTime(session.start_datetime);
            return dt.toFormat("hh:mm a");
        } catch (e) {
            console.warn("Failed to deserialize Odoo datetime, falling back to moment-timezone:", e);
            const userTimezone = session.user_context?.tz || 'UTC';
            const utcMoment = moment.utc(session.start_datetime);
            if (typeof moment.tz !== 'undefined' && userTimezone !== 'UTC') {
                const localMoment = utcMoment.tz(userTimezone);
                return localMoment.format("hh:mm A");
            } else {
                return utcMoment.local().format("hh:mm A");
            }
        }
    }

    /**
     * Get card style based on attendance status
     * Red: no show
     * Green: Show Up
     * Yellow: Replacement Instructor
     * @param {Object} session - Session object
     * @returns {String} - CSS style string
     */
    getCardStyle(session) {
        // Determine attendance status
        let backgroundColor = '#ffa8a1'; // Default red (show up)
        
        if (session.replacement_instructor_id && session.replacement_instructor_id[0] && session.state === 'completed') {
            // Yellow for replacement instructor
            backgroundColor = '#ffeb3b';
        } else if (!session.instructor_attendance_id && session.state === 'completed') {
            // Red for no show (completed but no attendance record)
            backgroundColor = '#ffa8a1';
        } else if (session.instructor_attendance_id && session.instructor_attendance_id[0]) {
            // Green for show up
            backgroundColor = '#98fb98';
        }
        
        return `background-color: ${backgroundColor}; border: 1px solid ${backgroundColor === '#98fb98' ? '#6aaa6a' : backgroundColor === '#ffeb3b' ? '#f9a825' : '#d32f2f'}; border-radius: 2px; padding: 2px 3px;`;
    }

    async onBranchChange(ev) {
        const val = ev.target.value;
        this.state.selectedBranchId = val ? parseInt(val) : null;
        await this.loadData();
    }

    async onInstructorChange(ev) {
        const val = ev.target.value;
        this.state.selectedInstructorId = val ? parseInt(val) : null;
        await this.loadData();
    }

    async goPreviousWeek() {
        const prevWeekStart = moment(this.state.currentWeekStart)
            .subtract(7, "days")
            .startOf("week");
        this.state.currentWeekStart = prevWeekStart.format("YYYY-MM-DD");
        await this.loadData();
    }

    async goNextWeek() {
        const nextWeekStart = moment(this.state.currentWeekStart)
            .add(7, "days")
            .startOf("week");
        this.state.currentWeekStart = nextWeekStart.format("YYYY-MM-DD");
        await this.loadData();
    }

    toggleCalendar(ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        
        const currentState = this.state.showCalendar;
        
        if (currentState) {
            this.state.showCalendar = false;
        } else {
            this.state.showCalendar = true;
            const newMonth = moment(this.state.currentWeekStart).format("YYYY-MM");
            if (this.state.calendarMonth !== newMonth) {
                this.state.calendarMonth = newMonth;
                this.state.calendarDaysCache = null;
                this.state.calendarDaysCacheKey = null;
            }
        }
    }

    async onDateSelected(ev) {
        const date = ev.target.closest('[data-date]')?.dataset.date || ev.target.dataset.date;
        
        if (!date) {
            return;
        }
        
        if (ev && ev.stopPropagation) {
            ev.stopPropagation();
        }
        
        const weekStart = moment(date).startOf("week").format("YYYY-MM-DD");
        this.state.currentWeekStart = weekStart;
        this.state.showCalendar = false;
        this.state.calendarDaysCache = null;
        this.state.calendarDaysCacheKey = null;
        await this.loadData();
    }

    getCalendarDays() {
        // Return empty array if calendar is hidden to avoid unnecessary calculations
        if (!this.state.showCalendar) {
            return [];
        }

        // Check cache
        const cacheKey = `${this.state.calendarMonth}-${this.state.currentWeekStart}`;
        if (this.state.calendarDaysCache && this.state.calendarDaysCacheKey === cacheKey) {
            return this.state.calendarDaysCache;
        }

        const monthStart = moment(this.state.calendarMonth).startOf("month");
        const monthEnd = moment(this.state.calendarMonth).endOf("month");
        const calendarStart = monthStart.clone().startOf("week"); // Start from Sunday
        const calendarEnd = monthEnd.clone().endOf("week"); // End on Saturday

        const days = [];
        const cursor = calendarStart.clone();
        const currentWeekStart = moment(this.state.currentWeekStart);
        const currentWeekEnd = currentWeekStart.clone().add(6, "days");
        const today = moment();

        while (cursor.isSameOrBefore(calendarEnd, "day")) {
            const dateStr = cursor.format("YYYY-MM-DD");
            const isCurrentMonth = cursor.month() === monthStart.month();
            const isSelectedWeek = cursor.isSameOrAfter(currentWeekStart, "day") && cursor.isSameOrBefore(currentWeekEnd, "day");
            const isToday = cursor.isSame(today, "day");

            days.push({
                date: dateStr,
                day: cursor.date(),
                isCurrentMonth,
                isSelectedWeek,
                isToday,
            });
            cursor.add(1, "day");
        }
        
        // Cache the result
        this.state.calendarDaysCache = days;
        this.state.calendarDaysCacheKey = cacheKey;
        
        return days;
    }

    goPreviousMonth() {
        this.state.calendarMonth = moment(this.state.calendarMonth).subtract(1, "month").format("YYYY-MM");
        this.state.calendarDaysCache = null;
        this.state.calendarDaysCacheKey = null;
    }

    goNextMonth() {
        this.state.calendarMonth = moment(this.state.calendarMonth).add(1, "month").format("YYYY-MM");
        this.state.calendarDaysCache = null;
        this.state.calendarDaysCacheKey = null;
    }

    getCalendarMonthLabel() {
        return moment(this.state.calendarMonth).format("MMMM YYYY");
    }

    async openClassScheduleForm(ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        
        const cardElement = ev.target.closest('.class-schedule-card');
        if (!cardElement || !cardElement.dataset.scheduleId) {
            return;
        }
        
        const scheduleId = parseInt(cardElement.dataset.scheduleId);
        if (!scheduleId) {
            return;
        }
        
        // Get the session data to determine the instructor
        const session = this.state.sessionsByDate[Object.keys(this.state.sessionsByDate).find(date => {
            const sessions = this.state.sessionsByDate[date];
            return sessions && sessions.some(s => s.class_schedule_id && s.class_schedule_id[0] === scheduleId);
        })]?.find(s => s.class_schedule_id && s.class_schedule_id[0] === scheduleId);
        
        if (!session) {
            this.notification.add('Session data not found. Please refresh and try again.', {
                type: 'warning',
            });
            return;
        }
        
        // Determine instructor ID: use replacement if exists, otherwise use main instructor
        const instructorId = (session.replacement_instructor_id && session.replacement_instructor_id[0]) 
            || (session.instructor_id && session.instructor_id[0])
            || null;
        
        if (!instructorId) {
            this.notification.add('Instructor information not available for this class.', {
                type: 'warning',
            });
            return;
        }
        
        try {
            // Call the method to get 3 months of attendance detail
            const detailRecords = await this.orm.call(
                'business.report.instructor.attendance.detail',
                'get_instructor_attendance_detail',
                [scheduleId, instructorId]
            );

            console.log(detailRecords);
            
            // Extract IDs from the recordset
            const detailIds = detailRecords || [];
            
            if (detailIds.length === 0) {
                // Show a message if no records found
                this.notification.add('No attendance records found for this class in the past 3 months.', {
                    type: 'info',
                });
                return;
            }
            
            // Open the detail view
            this.action.doAction({
                name: 'Instructor Attendance Detail',
                type: 'ir.actions.act_window',
                res_model: 'business.report.instructor.attendance.detail',
                domain: [['id', 'in', detailIds]],
                views: [[false, 'tree'], [false, 'form']],
                target: 'new',
                context: {
                    search_default_group_by_date: 1,
                },
            });
        } catch (error) {
            console.error('Error loading instructor attendance detail:', error);
            this.notification.add('Error loading attendance details. Please try again.', {
                type: 'danger',
            });
        }
    }
}

InstructorAttendanceBoard.template = "am_business_report.instructor_attendance_board";
registry.category("actions").add("am_business_report.instructor_attendance_board", InstructorAttendanceBoard);
