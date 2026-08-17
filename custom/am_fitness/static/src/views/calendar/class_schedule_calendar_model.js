/** @odoo-module **/

import { CalendarModel } from "@web/views/calendar/calendar_model";

export class ClassScheduleCalendarModel extends CalendarModel {

    async setup(params, services) {
        await super.setup(...arguments);

        this.prefetchObj = {
            records: {},
            filterSections: {}
        };

        try {
            const { sections, dynamicFiltersInfo } = await this.loadFilters(this.prefetchObj);
            this.prefetchObj.filterSections = sections;
            this.prefetchObj.records = await this.loadPreRecords();
        } catch (error) {
            console.error("[TrainerCalendarModel] Error in setup prefetch:", error);
        }
    }

    async load(params = {}) {
        Object.assign(this.meta, params);
        if (!this.meta.date) {
            this.meta.date =
                params.context && params.context.initial_date
                    ? this.env.services.datetime.deserializeDateTime(params.context.initial_date)
                    : luxon.DateTime.local();
        }

        if (!this.meta.scales.includes(this.meta.scale)) {
            this.meta.scale = this.meta.scales[0];
        }

        const data = { ...this.data };
        if(params.context){
            if(params.context.column){
                this.fieldColumnExt = params.context.column;
                this.meta.fieldNames.push(params.context.column);
            }
            if(params.context.hour_start){
                this.businessHourStart = params.context.hour_start;
            }
            if(params.context.hour_end){
                this.businessHourEnd = params.context.hour_end;
            }
            if(params.context.force_columns){
                this.forceColumnsExt = params.context.force_columns;
            }
        }

        await this.keepLast.add(this.updateData(data));
        this.data = data;
        this.notify();
    }

    get resources() {
        return this.data.resources || [];
    }

    async updateData(data) {
        await super.updateData(...arguments);

        if (!this.prefetchObj || !this.prefetchObj.records || Object.keys(this.prefetchObj.records).length === 0) {
            try {
                if (!this.prefetchObj) {
                    this.prefetchObj = {
                        records: {},
                        filterSections: {}
                    };
                }

                const { sections, dynamicFiltersInfo } = await this.loadFilters(this.prefetchObj);
                this.prefetchObj.filterSections = sections;
                this.prefetchObj.records = await this.loadPreRecords();
            } catch (error) {
                console.error("[TrainerCalendarModel] Error refreshing prefetch data:", error);
            }
        }

        data.resources = await this.loadResources(data);
    }

    async loadResources(data) {
        let resources = [];

        if (this.fieldColumnExt && this.forceColumnsExt) {
            return this.forceColumnsExt;
        }
        else if (this.fieldColumnExt) {
            var fieldName = this.fieldColumnExt;
            try {
                const employees = await this.orm.searchRead(
                    'hr.employee',
                    [['trainer_booking', '=', true]],
                    ['id', 'name']
                );

                resources = employees.map(employee => ({
                    id: employee.id,
                    title: employee.name
                }));

                if (this.prefetchObj && this.prefetchObj.records) {
                    const recordsCount = Object.keys(this.prefetchObj.records).length;

                    for (const [key, record] of Object.entries(this.prefetchObj.records)) {
                        if (record && record.rawRecord) {
                            const value = record.rawRecord[fieldName];
                            if (value) {
                                const title = record.rawRecord.trainer_name_display ||
                                            (Array.isArray(value) ? value[1] : 'N/A');
                                resources.push({
                                    'id': Array.isArray(value) ? value[0] : value,
                                    'title': title
                                });
                            }
                        }
                    }

                }

//                const hasIdFalse = resources.some(resource => resource.id === false);
//                if (!hasIdFalse) {
//                    resources.push({
//                        id: false,
//                        title: "N/A"
//                    });
//                }

                const uniqueResources = Array.from(
                    new Map(resources.map(item => [item.id, item])).values()
                );

                return uniqueResources;
            } catch (error) {
                console.error("[TrainerCalendarModel] Error loading resources:", error);
                return resources;
            }
        }
        return [];
    }

    async loadPreRecords() {
        // try {
            const rawRecords = await this.prefetchRecords();
            const records = {};
            for (const rawRecord of rawRecords) {
                records[rawRecord.id] = this.normalizeRecord(rawRecord);
            }
            return records;
        // } catch (error) {
        //     console.error("[TrainerCalendarModel] Error in loadPreRecords:", error);
        //     return {};
        // }
    }

    prefetchRecords() {
        const { fieldNames, resModel } = this.meta;
        return this.orm.searchRead(resModel, this.computePrefetchDomain(), fieldNames);
    }

    computePrefetchDomain() {
        const domain = [...this.meta.domain];

        if (this.prefetchObj && this.prefetchObj.filterSections &&
            Object.keys(this.prefetchObj.filterSections).length > 0) {
            domain.push(...this.computePrefetchFiltersDomain());
        }

        return domain;
    }

    computePrefetchFiltersDomain() {
        if (!this.prefetchObj || !this.prefetchObj.filterSections) {
            return [];
        }

        const authorizedValues = {};
        const avoidValues = {};

        for (const [fieldName, filterSection] of Object.entries(this.prefetchObj.filterSections)) {
            const filterAll = filterSection.filters.find((f) => f.type === "all");
            if (!(filterAll && filterAll.active)) {
                const filterSectionInfo = this.meta.filtersInfo[fieldName] || {};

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

    buildRawRecord(partialRecord, options = {}) {
        const data = super.buildRawRecord(...arguments);
        if(this.fieldColumnExt && partialRecord[this.fieldColumnExt]){
            data[this.fieldColumnExt] = partialRecord[this.fieldColumnExt];
        }
        return data;
    }

    makeContextDefaults(rawRecord) {
        const context = super.makeContextDefaults(...arguments);

        if(this.fieldColumnExt && rawRecord[this.fieldColumnExt]){
            context[`default_${this.fieldColumnExt}`] = rawRecord[this.fieldColumnExt];
        }
        return context;
    }
}
