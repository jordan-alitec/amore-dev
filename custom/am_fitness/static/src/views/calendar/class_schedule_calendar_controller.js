/** @odoo-module **/

import { CalendarController } from "@web/views/calendar/calendar_controller";
import { useService } from "@web/core/utils/hooks";

export class ClassScheduleCalendarController extends CalendarController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.state.showSidebar = true;
        this.state.studios = [];
        this.state.selectedStudioId = 0;  // 0 = All Studios
        this._loadStudios();
    }

    toggleSidebar() {
        this.state.showSidebar = !this.state.showSidebar;
        this._updateSidebarVisibility();
    }

    _updateSidebarVisibility() {
        const sidebarContainer = document.querySelector('.o_calendar_sidebar_container');
        if (sidebarContainer) {
            if (this.state.showSidebar) {
                sidebarContainer.classList.remove('sidebar-hidden');
            } else {
                sidebarContainer.classList.add('sidebar-hidden');
            }
        }
    }

    async _loadStudios() {
        try {
            const studios = await this.orm.searchRead(
                "branch.studio",
                [],
                ["name"]
            );
            this.state.studios = studios || [];
        } catch (error) {
            console.error("Error loading studios:", error);
        }
    }

    async onStudioChange(studioId) {
        const parsedId = studioId && studioId !== "0" ? parseInt(studioId) : 0;
        this.state.selectedStudioId = parsedId;
        await this._loadFilteredDataByStudio();
    }

    async _loadFilteredDataByStudio() {
        try {
            const baseDomain = Array.isArray(this.model.domain) ? this.model.domain : [];
            let finalDomain = [...baseDomain];

            if (this.state.selectedStudioId && this.state.selectedStudioId !== 0) {
                finalDomain = [
                    ...finalDomain,
                    ["studio_id", "=", this.state.selectedStudioId],
                ];
            }

            await this.model.load({
                domain: finalDomain,
            });
        } catch (error) {
            console.error("Error loading class schedules by studio:", error);
        }
    }
}
