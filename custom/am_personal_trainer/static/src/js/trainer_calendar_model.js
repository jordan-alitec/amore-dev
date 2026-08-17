/** @odoo-module **/

import { CalendarModel } from '@web/views/calendar/calendar_model';

export class TrainerCalendarModel extends CalendarModel {
    async setup(params, services) {
        await super.setup(...arguments);

        this.prefetchObj = {
            records: {},
            filterSections: {}
        };

        // Determine allowed companies from user context to avoid multi-company ACL issues
        const user = this.env.services && this.env.services.user ? this.env.services.user : undefined;
        this.allowedCompanies = (user && user.context && user.context.allowed_company_ids) ? user.context.allowed_company_ids : undefined;

        if (!this.meta.fieldNames.includes('member_name')) {
            this.meta.fieldNames.push('member_name');
        }
        if (!this.meta.fieldNames.includes('mobile')) {
            this.meta.fieldNames.push('mobile');
        }
        if (!this.meta.fieldNames.includes('membership')) {
            this.meta.fieldNames.push('membership');
        }

        // Ensure a default resource column for trainer calendar to avoid empty resource set
        if (!this.fieldColumnExt && this.meta && this.meta.resModel === 'trainer.booking') {
            this.fieldColumnExt = 'trainer_id';
            if (!this.meta.fieldNames.includes('trainer_id')) {
                this.meta.fieldNames.push('trainer_id');
            }
        }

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

        if (!this.meta.scales || !this.meta.scales.length) {
            this.meta.scales = ['day', 'week', 'month'];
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
                // Prepare domain and context for multi-company support
                const domain = [['trainer_booking', '=', true]];
                const context = {};
                
                // Add company constraint if available
                if (this.allowedCompanies && Array.isArray(this.allowedCompanies) && this.allowedCompanies.length > 0) {
                    domain.push(['company_id', 'in', this.allowedCompanies]);
                    context.allowed_company_ids = this.allowedCompanies;
                    context.company_id = this.allowedCompanies[0];
    
                } else {
                    console.warn('[TrainerCalendarModel] loadResources - No allowed companies found');
                }
                
                // Try hr.employee.public first to avoid multi-company issues
                let employees = [];
                try {
                    employees = await this.orm.searchRead(
                        'hr.employee.public',
                        domain,
                        ['id', 'name'],
                        { context }
                    );
                } catch (accessError) {
                    console.warn('[TrainerCalendarModel] hr.employee.public failed, trying hr.employee:', accessError.message);
                    try {
                        employees = await this.orm.searchRead(
                            'hr.employee',
                            domain,
                            ['id', 'name'],
                            { context }
                        );
                    } catch (hrError) {
                        console.error('[TrainerCalendarModel] Both hr.employee and hr.employee.public failed:', hrError.message);
                        // Return empty array to prevent calendar from breaking
                        employees = [];
                    }
                }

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
        // Fallback: provide a dummy resource to stabilize resource timegrid interactions
        return [{ id: 'dummy', title: 'Resources' }];
    }

    async loadPreRecords() {
        try {
            // Always try to load records, but handle multi-company restrictions gracefully
            const rawRecords = await this.prefetchRecords();
            const records = {};
            for (const rawRecord of rawRecords) {
                records[rawRecord.id] = this.normalizeRecord(rawRecord);
            }
            return records;
        } catch (error) {
            console.error("[TrainerCalendarModel] Error in loadPreRecords:", error);
            return {};
        }
    }

    async prefetchRecords() {
        const { fieldNames, resModel } = this.meta;
        const domain = this.computePrefetchDomain();
        
        // Prepare context with proper company handling
        const context = {};
        if (this.allowedCompanies && Array.isArray(this.allowedCompanies) && this.allowedCompanies.length > 0) {
            // Add company constraint to domain
            domain.push(["company_id", "in", this.allowedCompanies]);
            // Set company context for server-side filtering
            context.allowed_company_ids = this.allowedCompanies;
            context.company_id = this.allowedCompanies[0]; // Set primary company
            
           
        } else {
            console.warn('[TrainerCalendarModel] No allowed companies found, this may cause multi-company issues');
        }
        
        try {
            // Try to access the records with proper error handling
            return await this.orm.searchRead(resModel, domain, fieldNames, { context });
        } catch (error) {
            console.warn(`[TrainerCalendarModel] Access denied for ${resModel}:`, error.message);
            
            // For multi-company or security restriction errors, return empty array to prevent calendar from breaking
            if (error.message.includes('multi company') || error.message.includes('multi-company') || 
                error.message.includes('security restrictions')) {
                console.log('[TrainerCalendarModel] Multi-company or security restriction detected, returning empty array');
                return [];
            }
            
            // For other errors, return empty array to prevent calendar from breaking
            console.error("[TrainerCalendarModel] prefetchRecords error:", error);
            return [];
        }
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