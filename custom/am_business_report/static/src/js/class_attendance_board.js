/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, useState, onWillStart, onMounted, onWillUnmount } from "@odoo/owl";
import { formatDateTime } from "@web/core/l10n/dates";
import { session } from "@web/session";
import { deserializeDateTime } from "@web/core/l10n/dates";

export class ClassAttendanceBoard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = useState({
            branches: [],
            selectedBranchId: null,
            studios: [],
            selectedStudioId: null,
            // Start of the currently displayed week (YYYY-MM-DD, Sunday)
            currentWeekStart: moment().startOf("week").format("YYYY-MM-DD"),
            days: [],
            sessionsByDate: {}, // { 'YYYY-MM-DD': [session, ...] }
            attentionType: 'percentage', // 'percentage' or 'amount'
            attentionValue: 10.0, // percentage (0-100) or fixed amount
            showCalendar: false, // Whether calendar picker is visible
            calendarMonth: moment().format("YYYY-MM"), // Current month for calendar view
            calendarDaysCache: null, // Cache for calendar days to avoid recalculation
            calendarDaysCacheKey: null, // Key to invalidate cache
        });

        onWillStart(async () => {
            await this.loadBranches();
            await this.loadStudios();
            await this.loadSettings();
            await this.loadData();
        });

        onMounted(() => {
            // Temporarily disable click-outside handler to test
            // We'll add it back once the calendar opens correctly
            this.clickHandlerAttached = false;
        });

        onWillUnmount(() => {
            // Cleanup if needed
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

    async loadStudios() {
        const domain = [];
        
        // Filter studios by selected branch if a branch is selected
        if (this.state.selectedBranchId) {
            domain.push(["company_id", "=", this.state.selectedBranchId]);
        }
        // If no branch selected, show all studios (empty domain)
        
        const studios = await this.orm.searchRead(
            "branch.studio",
            domain,
            ["id", "name", "company_id","display_name"],
            { order: "name" }
        );
        this.state.studios = studios;
        
        // Reset selected studio if it's no longer in the filtered list
        if (this.state.selectedStudioId) {
            const studioExists = studios.some(s => s.id === this.state.selectedStudioId);
            if (!studioExists) {
                this.state.selectedStudioId = null;
            }
        }
    }

    async loadSettings() {
        const settings = await this.orm.call(
            "business.report.class.attendance",
            "get_class_attendance_settings",
            []
        );
        const attentionType = settings.attention_type || "percentage";
        const attentionValueStr = settings.attention_value || "10.0";
        // Handle 0 as a valid value (don't use || operator as 0 is falsy)
        const attentionValue = attentionValueStr !== null && attentionValueStr !== undefined && attentionValueStr !== ''
            ? parseFloat(attentionValueStr)
            : 10.0;
        // If parseFloat returns NaN, use default
        const attentionValueFinal = isNaN(attentionValue) ? 10.0 : attentionValue;

        this.state.attentionType = attentionType;
        this.state.attentionValue = attentionValueFinal;
    }

    async loadData() {
        // Prevent concurrent calls
        if (this._loadingData) {
            console.log('loadData already in progress, skipping');
            return;
        }
        
        this._loadingData = true;
        try {
            const startOfGrid = moment(this.state.currentWeekStart); // Sunday of current week
            const endOfGrid = startOfGrid.clone().add(6, "days"); // Saturday of current week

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

            if (this.state.selectedBranchId) {
                domain.push(["company_id", "=", this.state.selectedBranchId]);
            }

            if (this.state.selectedStudioId) {
                domain.push(["class_schedule_id.studio_id", "=", this.state.selectedStudioId]);
            }

            const sessions = await this.orm.searchRead(
                "business.report.class.attendance",
                domain,
                [
                    "class_date",
                    "class_id",
                    "class_schedule_id",
                    "instructor_name",
                    "attendance_count",
                    "attendance_wk_1",
                    "attendance_wk_2",
                    "attendance_wk_3",
                    "attendance_wk_4",
                    "company_id",
                    "start_datetime",
                    "class_limit",
                ],
                { order: "class_date, start_datetime" }
            );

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
            // Try to use Odoo's deserializeDateTime first (handles Odoo datetime format)
            const dt = deserializeDateTime(session.start_datetime);
            return dt.toFormat("hh:mm a");
            
        } catch (e) {
            // Fallback: manually convert UTC to user timezone
            // Parse as UTC (database stores in UTC)
            const utcDt = moment.utc(session.start_datetime);
            // Get user timezone from session context
            const userTz = session.user_context?.tz || session.tz;
            
            if (userTz && typeof moment.tz !== 'undefined') {
                // Convert to user timezone using moment-timezone
                return utcDt.tz(userTz).format("hh:mm A");
            } else if (userTz) {
                // If moment-timezone not available, use browser's timezone offset
                // This is a fallback - ideally moment-timezone should be available
                return utcDt.local().format("hh:mm A");
            } else {
                // No timezone info, use local browser time
                return utcDt.local().format("hh:mm A");
            }
        }
    }

    /**
     * Calculate the attention threshold for a session based on settings
     * @param {Object} session - Session object with class_limit
     * @returns {Number} - Threshold value (minimum attendance required)
     */
    getAttentionThreshold(session) {
        if (!session.class_limit) {
            return 0; // No threshold if no class limit
        }

        if (this.state.attentionType === 'percentage') {
            // Calculate percentage of class_limit
            return Math.ceil(session.class_limit * (this.state.attentionValue / 100));
        } else {
            // Fixed amount
            return this.state.attentionValue;
        }
    }

    /**
     * Check if session attendance is below attention threshold (should be red)
     * @param {Object} session - Session object
     * @returns {Boolean} - True if attendance is below threshold
     */
    isBelowAttentionLevel(session) {
        const threshold = this.getAttentionThreshold(session);
        return (session.attendance_count || 0) < threshold;
    }

    /**
     * Get card style string (always green, badges turn red individually)
     * @param {Object} session - Session object
     * @returns {String} - CSS style string
     */
    getCardStyle(session) {
        // Card always stays green, only individual badges turn red
        return `background-color: #98fb98; border: 1px solid #6aaa6a; border-radius: 2px; padding: 3px 4px;`;
    }

    /**
     * Get badge class based on attention level
     * @param {Object} session - Session object
     * @returns {String} - CSS class string
     */
    getBadgeClass(session) {
        return this.isBelowAttentionLevel(session) ? 'bg-danger text-white' : 'bg-light text-dark border border-dark';
    }

    /**
     * Check if previous week attendance is below threshold
     * @param {Object} session - Session object
     * @param {Number} weekNumber - Week number (1-4)
     * @returns {Boolean} - True if attendance is below threshold
     */
    isPreviousWeekBelowThreshold(session, weekNumber) {
        const threshold = this.getAttentionThreshold(session);
        const attendance = session[`attendance_wk_${weekNumber}`] || 0;
        return attendance < threshold;
    }

    /**
     * Get previous week badge class based on attention level
     * @param {Object} session - Session object
     * @param {Number} weekNumber - Week number (1-4)
     * @returns {String} - CSS class string
     */
    getPreviousWeekBadgeClass(session, weekNumber) {
        return this.isPreviousWeekBelowThreshold(session, weekNumber) 
            ? 'bg-danger text-white' 
            : 'bg-light-orange text-dark border border-dark rounded-0';
    }

    async onBranchChange(ev) {
        const val = ev.target.value;
        this.state.selectedBranchId = val ? parseInt(val) : null;
        // Reset studio selection when branch changes
        this.state.selectedStudioId = null;
        // Reload studios when branch changes (filtered by new branch)
        await this.loadStudios();
        await this.loadData();
    }

    async onStudioChange(ev) {
        const val = ev.target.value;
        this.state.selectedStudioId = val ? parseInt(val) : null;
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
        
        // Simple toggle - no complex logic for now
        const currentState = this.state.showCalendar;
        console.log('toggleCalendar called, currentState:', currentState);
        
        if (currentState) {
            // Closing
            this.state.showCalendar = false;
            console.log('Calendar closed, showCalendar:', this.state.showCalendar);
        } else {
            // Opening
            this.state.showCalendar = true;
            // Set month to current week's month
            const newMonth = moment(this.state.currentWeekStart).format("YYYY-MM");
            if (this.state.calendarMonth !== newMonth) {
                this.state.calendarMonth = newMonth;
                // Invalidate cache when month changes
                this.state.calendarDaysCache = null;
                this.state.calendarDaysCacheKey = null;
            }
            console.log('Calendar opened, showCalendar:', this.state.showCalendar);
        }
    }

    async onDateSelected(ev) {
        // Get the date from the data attribute
        const date = ev.target.closest('[data-date]')?.dataset.date || ev.target.dataset.date;
        
        if (!date) {
            console.error('No date found in onDateSelected');
            return;
        }
        
        if (ev && ev.stopPropagation) {
            ev.stopPropagation();
        }
        
        // Calculate the start of the week (Sunday) for the selected date
        const weekStart = moment(date).startOf("week").format("YYYY-MM-DD");
        this.state.currentWeekStart = weekStart;
        this.state.showCalendar = false;
        // Invalidate cache when week changes
        this.state.calendarDaysCache = null;
        this.state.calendarDaysCacheKey = null;
        await this.loadData();
    }

    getCalendarDays() {
        // Only calculate if calendar is visible to avoid unnecessary calculations
        if (!this.state.showCalendar) {
            return [];
        }
        
        // Create cache key based on month and current week
        const cacheKey = `${this.state.calendarMonth}-${this.state.currentWeekStart}`;
        
        // Return cached result if available and valid
        if (this.state.calendarDaysCache && this.state.calendarDaysCacheKey === cacheKey) {
            return this.state.calendarDaysCache;
        }
        
        // Calculate calendar days
        const month = moment(this.state.calendarMonth);
        const startOfMonth = month.clone().startOf("month");
        const endOfMonth = month.clone().endOf("month");
        const startOfGrid = startOfMonth.clone().startOf("week"); // Sunday
        const endOfGrid = endOfMonth.clone().endOf("week"); // Saturday

        const days = [];
        const cursor = startOfGrid.clone();
        const currentWeekStart = moment(this.state.currentWeekStart);

        while (cursor.isSameOrBefore(endOfGrid, "day")) {
            const isCurrentMonth = cursor.month() === month.month();
            const isSelectedWeek = cursor.isSameOrAfter(currentWeekStart, "day") && 
                                   cursor.isBefore(currentWeekStart.clone().add(7, "days"), "day");
            const isToday = cursor.isSame(moment(), "day");

            days.push({
                date: cursor.format("YYYY-MM-DD"),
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
        // Invalidate cache
        this.state.calendarDaysCache = null;
        this.state.calendarDaysCacheKey = null;
    }

    goNextMonth() {
        this.state.calendarMonth = moment(this.state.calendarMonth).add(1, "month").format("YYYY-MM");
        // Invalidate cache
        this.state.calendarDaysCache = null;
        this.state.calendarDaysCacheKey = null;
    }

    getCalendarMonthLabel() {
        return moment(this.state.calendarMonth).format("MMMM YYYY");
    }

    async openClassScheduleForm(ev) {
        // Prevent event propagation
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
        }
        
        // Get session from data attribute or event target
        const cardElement = ev.target.closest('.class-schedule-card');
        if (!cardElement || !cardElement.dataset.scheduleId) {
            return;
        }
        
        const scheduleId = parseInt(cardElement.dataset.scheduleId);
        if (!scheduleId) {
            return;
        }
        
        try {
            // Use server-side helper on instructor attendance detail report
            // to get all related class sessions for the same master schedule
            // over the past 3 months, ignoring instructor.
            const detailIds = await this.orm.call(
                'business.report.instructor.attendance.detail',
                'get_master_schedule_attendance_detail',
                [scheduleId]
            );

            if (!detailIds || detailIds.length === 0) {
                return;
            }

            // Open list view of instructor attendance detail records
            this.action.doAction({
                type: 'ir.actions.act_window',
                name: 'Instructor Attendance Detail',
                res_model: 'business.report.instructor.attendance.detail',
                views: [[false, 'tree'], [false, 'form']],
                target: 'new',
                domain: [['id', 'in', detailIds]],
                // No default grouping so all lines are shown (effectively "expanded")
                context: {},
            });
        } catch (error) {
            console.error('Error opening class attendance detail:', error);
            // Fallback to original form view if error occurs
            this.action.doAction({
                type: 'ir.actions.act_window',
                res_model: 'class.schedule',
                res_id: scheduleId,
                views: [[false, 'form']],
                target: 'new',
                context: {
                    edit: false,
                    create: false,
                    delete: false,
                },
            });
        }
    }
}

ClassAttendanceBoard.template = "am_business_report.ClassAttendanceBoard";

registry.category("actions").add("am_business_report.class_attendance_board", ClassAttendanceBoard);

