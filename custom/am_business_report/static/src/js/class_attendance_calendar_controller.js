/** @odoo-module **/

import { CalendarController } from "@web/views/calendar/calendar_controller";
import { useService } from "@web/core/utils/hooks";
import { useState, onWillStart } from "@odoo/owl";

export class ClassAttendanceCalendarController extends CalendarController {
    setup() {
        super.setup();
        this.orm = useService("orm");

        this.state = useState({
            ...this.state,
            branches: [],
            selectedBranchId: null,
        });

        onWillStart(async () => {
            await this.loadBranches();
        });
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

    async onBranchChange(ev) {
        const branchId = ev.target.value ? parseInt(ev.target.value) : null;
        this.state.selectedBranchId = branchId;
        await this.loadFilteredData();
    }

    async loadFilteredData() {
        let domain = [];
        if (this.state.selectedBranchId) {
            domain = [["company_id", "=", this.state.selectedBranchId]];
        }
        await this.model.load({ domain });
    }
}
