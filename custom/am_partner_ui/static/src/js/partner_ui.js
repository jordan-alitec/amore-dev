/** @odoo-module **/

import { FormController } from "@web/views/form/form_controller";
import { patch } from "@web/core/utils/patch";

patch(FormController.prototype, "am_partner_ui.FormController", {
    setup() {
        this._super(...arguments);
    },
});

// Handle accordion expand/collapse for section headers
document.addEventListener('DOMContentLoaded', function () {
    // Use event delegation since the DOM might not be ready
    document.addEventListener('click', function (e) {
        // Check if clicked element is an accordion header or its child
        const header = e.target.closest('.o_am_accordion_header');

        if (header) {
            const accordionGroup = header.closest('.o_am_accordion_group');
            const content = accordionGroup.querySelector('.o_am_accordion_content');
            const chevron = header.querySelector('.o_am_chevron');

            if (content && chevron) {
                const isCurrentlyCollapsed = content.classList.contains('o_am_collapsed');

                // Collapse all accordion sections first
                const allAccordionGroups = document.querySelectorAll('.o_am_accordion_group');
                allAccordionGroups.forEach(group => {
                    const groupContent = group.querySelector('.o_am_accordion_content');
                    const groupChevron = group.querySelector('.o_am_chevron');

                    if (groupContent && groupChevron) {
                        groupContent.classList.add('o_am_collapsed');
                        groupChevron.classList.remove('fa-chevron-down');
                        groupChevron.classList.add('fa-chevron-right');
                    }
                });

                // If the clicked section was collapsed, expand it
                if (isCurrentlyCollapsed) {
                    content.classList.remove('o_am_collapsed');
                    chevron.classList.remove('fa-chevron-right');
                    chevron.classList.add('fa-chevron-down');
                }
                // If it was already expanded, it stays collapsed (all sections collapsed)
            }
        }
    });
});
