/** @odoo-module **/

import { registry } from "@web/core/registry";

// Simple service to handle row clicks for instructor attendance detail
registry.category("services").add("instructor_attendance_detail_click", {
    dependencies: ["action", "orm"],
    start(env, { action, orm }) {
        const clickHandler = async (ev) => {
            const row = ev.target.closest('tr[data-id]');
            if (!row) return;
            
            // Check if we're in the instructor attendance detail list view
            const listView = row.closest('.o_list_view');
            if (!listView) return;
            
            // Check if this is our model by looking for the model name in the view
            const viewManager = listView.closest('.o_view_manager');
            if (!viewManager) return;
            
            // Try to get the model from various possible locations
            let isInstructorDetail = false;
            const possibleSelectors = [
                '[data-res-model="business.report.instructor.attendance.detail"]',
                '.o_controller[data-res-model="business.report.instructor.attendance.detail"]',
            ];
            
            for (const selector of possibleSelectors) {
                if (viewManager.querySelector(selector) || document.querySelector(selector)) {
                    isInstructorDetail = true;
                    break;
                }
            }
            
            // Also check the URL or window location
            if (window.location.href.includes('business.report.instructor.attendance.detail')) {
                isInstructorDetail = true;
            }
            
            if (!isInstructorDetail) return;
            
            // Don't handle clicks on interactive elements
            if (ev.target.tagName === 'BUTTON' || 
                ev.target.closest('button') || 
                ev.target.tagName === 'A' || 
                ev.target.closest('a') ||
                ev.target.tagName === 'INPUT' ||
                ev.target.closest('input') ||
                ev.target.closest('.o_list_record_selector')) {
                return;
            }
            
            // Get record ID
            const recordId = parseInt(row.dataset.id);
            if (!recordId) return;
            
            // Get class_schedule_id from the record using ORM
            try {
                const records = await orm.searchRead(
                    "business.report.instructor.attendance.detail",
                    [["id", "=", recordId]],
                    ["class_schedule_id"],
                    { limit: 1 }
                );
                
                if (records && records.length > 0 && records[0].class_schedule_id) {
                    const classScheduleId = records[0].class_schedule_id[0];
                    
                    // Open class schedule form
                    action.doAction({
                        type: 'ir.actions.act_window',
                        name: 'Class Schedule',
                        res_model: 'class.schedule',
                        res_id: classScheduleId,
                        views: [[false, 'form']],
                        target: 'current',
                        context: {
                            edit: false,
                            create: false,
                            delete: false,
                        },
                    });
                }
            } catch (error) {
                console.error('Error opening class schedule:', error);
            }
        };
        
        // Use capture phase to catch clicks early
        document.addEventListener('click', clickHandler, true);
        
        return {
            stop() {
                document.removeEventListener('click', clickHandler, true);
            }
        };
    },
});
