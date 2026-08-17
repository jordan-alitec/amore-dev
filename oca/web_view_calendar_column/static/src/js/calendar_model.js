/** @odoo-module **/

import { CalendarModel } from '@web/views/calendar/calendar_model';
import { patch } from "@web/core/utils/patch";
import {
    serializeDate,
    serializeDateTime,
    deserializeDate,
    deserializeDateTime,
} from "@web/core/l10n/dates";
import { KeepLast } from "@web/core/utils/concurrency";


patch(CalendarModel.prototype, "calendar_column_model", {
    async setup(params, services) {
        await this._super(...arguments);
        if (!this.meta.fieldNames.includes('membership') && this.meta.fieldNames.includes('therapist_id')) {
            this.meta.fieldNames.push('membership');
        }
        if (!this.meta.fieldNames.includes('therapist_name_display') && this.meta.fieldNames.includes('therapist_id')) {
            this.meta.fieldNames.push('therapist_name_display');
        }
        if (!this.meta.fieldNames.includes('partner_mobile') && this.meta.fieldNames.includes('therapist_id')) {
            this.meta.fieldNames.push('partner_mobile');
        }
        if (!this.meta.fieldNames.includes('equipment_names') && this.meta.fieldNames.includes('therapist_id')) {
            this.meta.fieldNames.push('equipment_names');
        }
        if (!this.meta.fieldNames.includes('category_code') && this.meta.fieldNames.includes('therapist_id')) {
            this.meta.fieldNames.push('category_code');
        }
        if (!this.meta.fieldNames.includes('calendar_msg') && this.meta.fieldNames.includes('therapist_id')) {
            this.meta.fieldNames.push('calendar_msg');
        }
        await this.prefetchRecs()
    },

    async load(params = {}) {
        Object.assign(this.meta, params);
        if (!this.meta.date) {
            this.meta.date =
                params.context && params.context.initial_date
                    ? deserializeDateTime(params.context.initial_date)
                    : luxon.DateTime.local();
        }
        // Prevent picking a scale that is not supported by the view
        if (!this.meta.scales.includes(this.meta.scale)) {
            this.meta.scale = this.meta.scales[0];
        }
        const data = { ...this.data };
        if(params.context){
            if(params.context.column){
                this.fieldColumnExt = params.context.column;
                this.meta.fieldNames.push(params.context.column)
            }
            if(params.context.hour_start){
                this.businessHourStart = params.context.hour_start;
            }
            if(params.context.hour_end){
                this.businessHourEnd = 23;
            }
            if(params.context.force_columns){
                this.forceColumnsExt = params.context.force_columns;
            }
        }
        await this.keepLast.add(this.updateData(data));
        this.data = data;
        this.notify();
    },

    get resources() {
        return this.data.resources;
    },

    async updateData(data) {
        await this._super(...arguments);
        data.resources = await this.loadResources(data);
//        data.therapistAvailability = this.therapistAvailability;
    },

    async loadResources(data) {
        let resources = [];
        if (this.fieldColumnExt && this.forceColumnsExt) {
            return this.forceColumnsExt;
        }
        else if (this.fieldColumnExt) {
            var fieldName = this.fieldColumnExt;
            var elements = data.records;
            _.each(this.prefetchObj.records, function (event) {
                event = event.rawRecord
                var value = event[fieldName];
                const title = event.therapist_name_display || (Array.isArray(value) ? value[1] : 'N/A');
                resources.push({'id':_.isArray(value) ? value[0] : value,'title': title})
            });

            let hasIdFalse = resources.some(resource => resource.id === false);
            if (!hasIdFalse) {
                resources.push({
                    id: false,
                    title: "N/A"
                });
            }

//            const currentDate = this.meta.date;
//            let calendarStart, calendarEnd;
//
//            switch (this.meta.scale) {
//                case 'day':
//                    calendarStart = currentDate.startOf('day');
//                    calendarEnd = currentDate.endOf('day');
//                    break;
//                case 'week':
//                    calendarStart = currentDate.startOf('week');
//                    calendarEnd = currentDate.endOf('week');
//                    break;
//                case 'month':
//                    calendarStart = currentDate.startOf('month');
//                    calendarEnd = currentDate.endOf('month');
//                    break;
//                default:
//                    calendarStart = currentDate.startOf('day');
//                    calendarEnd = currentDate.endOf('day');
//            }
//
//            const startStr = calendarStart.toFormat("yyyy-MM-dd HH:mm:ss");
//            const endStr = calendarEnd.toFormat("yyyy-MM-dd HH:mm:ss");
            const employees = await this.orm.call(
                'hr.employee',
                'get_therapist_list',
                []
            );
//            const availability = await this.orm.searchRead(
//                'employee.calendar.available',
//                [
//                    ['employee_id', 'in', employees.map(e => e.id)],
//                    ['available_datetime_start', '<=', endStr],
//                    ['available_datetime_end', '>=', startStr]
//                ],
//                ['employee_id', 'available_datetime_start', 'available_datetime_end']
//            );
//
//            this.therapistAvailability = new Map();
//
//            if (Array.isArray(employees)) {
//                employees.forEach(employee => {
//                    const therapistSlots = availability.filter(
//                        slot => slot.employee_id[0] === employee.id
//                    );
//
//                    const dayStart = luxon.DateTime.fromSQL(startStr);
//                    const businessStart = dayStart.set({
//                        hour: 10,
//                        minute: 0,
//                        second: 0
//                    });
//                    const businessEnd = dayStart.set({
//                        hour: 22,
//                        minute: 0,
//                        second: 0
//                    });
//
//                    if (therapistSlots.length) {
//                        const sortedSlots = therapistSlots.sort((a, b) =>
//                            a.available_datetime_start.localeCompare(b.available_datetime_start)
//                        );
//
//                        const blockingEvents = [];
//                        const firstSlot = sortedSlots[0];
//                        const firstSlotStart = luxon.DateTime.fromSQL(firstSlot.available_datetime_start, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
//
//                        if (firstSlotStart > businessStart) {
//                            blockingEvents.push({
//                                id: `block-${employee.id}-start`,
//                                resourceId: employee.id,
//                                start: businessStart.toISO(),
//                                end: firstSlotStart.toISO(),
//                                display: 'background',
//                                overlap: false,
//                                backgroundColor: '#808080',
//                                extendedProps: {
//                                    isBlocking: true
//                                }
//                            });
//                        }
//
//                        for (let i = 0; i < sortedSlots.length - 1; i++) {
//                            const currentSlotEnd = luxon.DateTime.fromSQL(sortedSlots[i].available_datetime_end, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
//                            const nextSlotStart = luxon.DateTime.fromSQL(sortedSlots[i + 1].available_datetime_start, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
//
//                            if (currentSlotEnd < nextSlotStart) {
//                                blockingEvents.push({
//                                    id: `block-${employee.id}-${i}`,
//                                    resourceId: employee.id,
//                                    start: currentSlotEnd.toISO(),
//                                    end: nextSlotStart.toISO(),
//                                    display: 'background',
//                                    overlap: false,
//                                    backgroundColor: '#808080',
//                                    extendedProps: {
//                                        isBlocking: true
//                                    }
//                                });
//                            }
//                        }
//
//                        const lastSlot = sortedSlots[sortedSlots.length - 1];
//                        const lastSlotEnd = luxon.DateTime.fromSQL(lastSlot.available_datetime_end, { zone: 'UTC' }).setZone(luxon.Settings.defaultZone);
//
//                        if (lastSlotEnd < businessEnd) {
//                            blockingEvents.push({
//                                id: `block-${employee.id}-end`,
//                                resourceId: employee.id,
//                                start: lastSlotEnd.toISO(),
//                                end: businessEnd.toISO(),
//                                display: 'background',
//                                overlap: false,
//                                backgroundColor: '#808080',
//                                extendedProps: {
//                                    isBlocking: true
//                                }
//                            });
//                        }
//
//                        this.therapistAvailability.set(employee.id, blockingEvents);
//                    }
//                    else {
//                        this.therapistAvailability.set(employee.id, [{
//                            id: `block-${employee.id}-full`,
//                            resourceId: employee.id,
//                            start: businessStart.toISO(),
//                            end: businessEnd.toISO(),
//                            display: 'background',
//                            overlap: false,
//                            backgroundColor: '#808080',
//                            extendedProps: {
//                                isBlocking: true
//                            }
//                        }]);
//                    }
//                });
//            }
//
            const employeeResources = employees.map(employee => ({
                id: employee.id,
                title: employee.therapist_name_display
            }));

            const combinedResources = [...resources, ...employeeResources];
            const uniqueResources = Array.from(
                new Map(combinedResources.map(item => [item.id, item])).values()
            );

//            if (this.therapistAvailability) {
//                this.notify();
//            }

            return uniqueResources;
        }
        return [];
    },

    buildRawRecord(partialRecord, options = {}) {
        const data = this._super(...arguments);
        if(this.fieldColumnExt && partialRecord[this.fieldColumnExt]){
            data[this.fieldColumnExt] = partialRecord[this.fieldColumnExt]
        }
        return data;
    },

    makeContextDefaults(rawRecord) {
        const context = this._super(...arguments);

        if(this.fieldColumnExt && rawRecord[this.fieldColumnExt]){
            context[`default_${this.fieldColumnExt}`] = rawRecord[this.fieldColumnExt];
        }
        return context;
    },

    async prefetchRecs(){
        this.prefetchObj = {}
        this.prefetchObj.filterSections = {}
        const { sections, dynamicFiltersInfo } = await this.loadFilters(this.prefetchObj);
        this.prefetchObj.filterSections = sections;
        this.prefetchObj.records = await this.loadPreRecords();
        const dynamicSections = await this.loadDynamicFilters(this.prefetchObj, dynamicFiltersInfo);

        // Apply newly computed filter sections
        Object.assign(this.prefetchObj.filterSections, dynamicSections);

        // Remove records that don't match dynamic filters
        for (const [recordId, record] of Object.entries(this.prefetchObj.records)) {
            for (const [fieldName, filterInfo] of Object.entries(dynamicSections)) {
                for (const filter of filterInfo.filters) {
                    const rawValue = record.rawRecord[fieldName];
                    const value = Array.isArray(rawValue) ? rawValue[0] : rawValue;
                    if (filter.value === value && !filter.active) {
                        delete this.prefetchObj.records[recordId];
                    }
                }
            }
        }
    },

    async loadPreRecords() {
        const rawRecords = await this.prefetchRecords();
        const records = {};
        for (const rawRecord of rawRecords) {
            records[rawRecord.id] = this.normalizeRecord(rawRecord);
        }
        return records;
    },

    prefetchRecords() {
        const { fieldNames, resModel } = this.meta;
        return this.orm.searchRead(resModel, this.computePrefetchDomain(), fieldNames);
    },

    computePrefetchDomain() {
        return [
            ...this.meta.domain,
            ...this.computePrefetchFiltersDomain(),
        ];
    },

    computePrefetchFiltersDomain() {
        // List authorized values for every field
        // fields with an active "all" filter are skipped
        const authorizedValues = {};
        const avoidValues = {};

        for (const [fieldName, filterSection] of Object.entries(this.prefetchObj.filterSections)) {
            // Skip "all" filters because they do not affect the domain
            const filterAll = filterSection.filters.find((f) => f.type === "all");
            if (!(filterAll && filterAll.active)) {
                const filterSectionInfo = this.meta.filtersInfo[fieldName];

                // Loop over subfilters to complete authorizedValues
                for (const filter of filterSection.filters) {
                    if (filterSectionInfo.writeResModel) {
                        if (!authorizedValues[fieldName]) {
                            authorizedValues[fieldName] = [];
                        }
                        if (filter.active) {
                            authorizedValues[fieldName].push(filter.value);
                        }
                    } else {
                        if (!filter.active) {
                            if (!avoidValues[fieldName]) {
                                avoidValues[fieldName] = [];
                            }
                            avoidValues[fieldName].push(filter.value);
                        }
                    }
                }
            }
        }

        // Compute the domain
        const domain = [];
        for (const field in authorizedValues) {
            domain.push([field, "in", authorizedValues[field]]);
        }
        for (const field in avoidValues) {
            if (avoidValues[field].length > 0) {
                domain.push([field, "not in", avoidValues[field]]);
            }
        }
        return domain;
    }

})

