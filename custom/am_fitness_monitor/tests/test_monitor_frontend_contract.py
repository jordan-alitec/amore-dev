from pathlib import Path
import re
from xml.etree import ElementTree

from odoo.tests.common import tagged
from odoo.tests import TransactionCase


@tagged("post_install", "-at_install")
class TestMonitorFrontendContract(TransactionCase):
    def test_monitor_uses_only_secured_staff_rpc_surface(self):
        source = self._monitor_source()
        forbidden = (
            "get_kiosk_monitor_snapshot",
            "fitness.bus.wrapper",
            "poll_bus",
            "test_bus_connection",
            "send_test_notification",
            "check_recent_notifications",
            "__WOWL_DEBUG__",
        )
        for token in forbidden:
            self.assertNotIn(token, source)

        for method in (
            "monitor_get_queue",
            "monitor_sync",
            "monitor_get_detail",
            "action_allow_gym",
            "action_cancel_allow_gym",
            "action_acknowledge_alert",
            "monitor_get_unpaid_invoice_details",
        ):
            self.assertIn(method, source)

        literal_rpc_methods = set(
            re.findall(r"method:\s*['\"]([^'\"]+)['\"]", source)
        )
        self.assertLessEqual(
            literal_rpc_methods,
            {
                "monitor_get_queue",
                "monitor_sync",
                "monitor_get_detail",
                "action_allow_gym",
                "action_cancel_allow_gym",
                "action_acknowledge_alert",
                "monitor_get_unpaid_invoice_details",
            },
        )

    def test_monitor_declares_resilient_sync_policy_and_cursor(self):
        source = self._monitor_source()
        self.assertIn("LIVE_SYNC_POLICY", source)
        self.assertIn("amore.kiosk.monitor.cursor.", source)
        self.assertIn("sessionStorage", source)
        self.assertIn("has_more", source)
        self.assertIn("kiosk_monitor_checkin", source)

    def test_bus_invalidation_never_enters_the_render_model(self):
        source = self._monitor_source()
        handler = source[source.index("_onBusNotification:") : source.index("_syncFromCursor:")]
        self.assertIn("monitor_get_detail", handler)
        self.assertNotIn("_mergeAuthoritativeRecord(payload", handler)
        self.assertNotIn("latest_checkin = payload", handler)

    def test_recovery_polls_sync_only_and_never_polls_for_approval(self):
        source = self._monitor_source()
        scheduler = source[source.index("_scheduleSync:") : source.index("_mergeAuthoritativeRecord:")]
        self.assertIn("_runRecoverySync", scheduler)
        self.assertNotIn("action_allow_gym", scheduler)
        self.assertNotIn("waiting_rescan", scheduler)
        self.assertNotIn("approval", source.lower())
        self.assertIn("addEventListener('disconnect'", source)
        self.assertIn("addEventListener('reconnecting'", source)
        self.assertIn("addEventListener('connect'", source)
        self.assertIn("addEventListener('reconnect'", source)
        self.assertIn("this.busConnected = true", source)

    def test_invoice_dialog_renders_protected_rows_as_content(self):
        source = self._monitor_source()
        invoice_handler = source[
            source.index("_onViewInvoiceDetails:") : source.index("_updateCountdowns:")
        ]
        self.assertIn("$content: $table", invoice_handler)
        self.assertNotIn("Dialog.alert", invoice_handler)

    def test_refresh_and_detail_hydration_have_generation_boundaries(self):
        source = self._monitor_source()
        self.assertIn("syncGeneration", source)
        self.assertIn("detailHydrationsById", source)
        self.assertIn("pendingInvalidationsById", source)
        refresh_handler = source[
            source.index("_onReloadCheckins:") : source.index("_onApplyFilters:")
        ]
        self.assertIn("syncGeneration", refresh_handler)
        self.assertIn("detailHydrationsById", refresh_handler)

    def test_fire_and_forget_recovery_and_sensitive_actions_handle_errors(self):
        source = self._monitor_source()
        self.assertIn("_runRecoverySync", source)
        invoice_handler = source[
            source.index("_onViewInvoiceDetails:") : source.index("_updateCountdowns:")
        ]
        acknowledge_handler = source[
            source.index("_onAcknowledgeAlert:") : source.index("_onViewInvoiceDetails:")
        ]
        self.assertIn("catch", invoice_handler)
        self.assertIn("displayNotification", invoice_handler)
        self.assertNotIn("this.recordsById[checkinId] || record", invoice_handler)
        self.assertIn("catch", acknowledge_handler)
        self.assertIn("displayNotification", acknowledge_handler)

    def test_odoo_datetimes_are_explicitly_parsed_as_utc(self):
        source = self._monitor_source()
        formatter = source[
            source.index("_formatDisplayTime:") : source.index("_getRecordImageUrl:")
        ]
        self.assertIn("moment.utc", formatter)
        self.assertNotIn("moment(value)", formatter)

    def test_monitor_renders_activity_and_semantic_alert_cards(self):
        source = self._monitor_source()
        template = self._monitor_template()

        self.assertIn("record.next_activity", source)
        self.assertIn("o_monitor_alert_card", source)
        self.assertIn("Late class arrival", source)
        self.assertIn("Outstanding invoice", source)
        self.assertIn("Member birthday", source)
        self.assertNotIn(".text(alert.code)", source)
        self.assertNotIn("Minutes late", source)
        self.assertNotIn("minutes late", source)
        self.assertNotIn("R1 Late for class", template)
        self.assertNotIn("O1 Invoice", template)
        self.assertNotIn("O2 Birthday", template)
        self.assertIn('value="R1_CLASS_LATE"', template)
        self.assertIn('value="O1"', template)
        self.assertIn('value="O2"', template)

    def test_monitor_maintains_a_separate_unresolved_alert_work_queue(self):
        source = self._monitor_source()

        self.assertIn("alert_items", source)
        self.assertIn("alertRecordsById", source)
        self.assertIn("_hasUnacknowledgedAlerts", source)

    def test_member_alert_panel_only_renders_for_current_window_alert_records(self):
        source = self._monitor_source()
        renderer = source[
            source.index('_renderAlerts:') :
            source.index('_renderRecentCheckins:')
        ]

        self.assertIn('ALERT_SUMMARY_WINDOW_HOURS = 24', source)
        self.assertIn('this._isWithinAlertSummaryWindow(record)', renderer)
        self.assertIn('this._hasUnacknowledgedAlerts(record)', renderer)
        self.assertLess(
            renderer.index('if (!groups.length)'),
            renderer.index('o_monitor_member_alerts_panel'),
        )
        self.assertNotIn('No unresolved alerts', renderer)

    def test_alert_work_queue_uses_compact_actionable_rows_in_a_bounded_panel(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()

        self.assertIn(
            'o_monitor_member_alert_row', source
        )
        self.assertIn("o_monitor_acknowledge_alert", source)
        self.assertIn(".o_monitor_member_alerts_panel", stylesheet)
        self.assertIn("max-height: 485px", stylesheet)
        self.assertIn("overflow: auto", stylesheet)

    def test_member_alert_summary_groups_types_and_drills_into_member_actions(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()

        self.assertIn('_groupAlertRecords:', source)
        self.assertIn('memberIds', source)
        self.assertIn('o_monitor_alert_group', source)
        self.assertIn("'click .o_monitor_alert_group': '_onOpenAlertGroup'", source)
        self.assertIn('_onOpenAlertGroup:', source)
        self.assertIn('o_monitor_alert_group_member', source)
        self.assertIn('o_monitor_acknowledge_alert', source)
        self.assertIn('o_monitor_invoice_details', source)
        self.assertIn("memberCount === 1 ? ' member' : ' members'", source)
        self.assertIn('.o_monitor_alert_group', stylesheet)
        self.assertIn('.o_monitor_alert_group_member', stylesheet)

    def test_alert_labels_and_group_members_open_member_forms(self):
        source = self._monitor_source()
        group_handler = source[
            source.index('_onOpenAlertGroup:') :
            source.index('_onViewInvoiceDetails:')
        ]
        member_handler = source[
            source.index('_onOpenMemberForm:') :
            source.index('_onToggleCheckinQueue:')
        ]

        self.assertIn("O4: 'Locker Expiring'", source)
        self.assertIn("O6: 'Refeerral'", source)
        self.assertNotIn('Locker expiry approaching', source)
        self.assertNotIn('Referral milestone', source)
        self.assertIn('this._enableMemberNavigation($member, record)', group_handler)
        self.assertIn(
            "$content.on('click keydown', '.o_monitor_alert_group_member'",
            group_handler,
        )
        self.assertIn('o_monitor_alert_group_member_actions', member_handler)

    def test_monitor_cards_open_membership_and_recent_queue_is_disclosed(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()
        template = self._monitor_template()

        self.assertIn("_enableMemberNavigation", source)
        self.assertIn("_onOpenMemberForm", source)
        self.assertIn("res_model: 'res.partner'", source)
        self.assertIn("o_monitor_member_card", source)
        self.assertIn("o_monitor_action_area, .o_monitor_alert_card_actions", source)
        self.assertIn("records.slice(0, 6)", source)
        self.assertIn("_openCheckinHistory", source)
        self.assertIn("View all check-ins", template)
        self.assertIn(".o_monitor_member_card", stylesheet)
        self.assertIn(".o_monitor_checkin_queue_toggle", stylesheet)

    def test_checkin_history_uses_requested_copy_and_six_records(self):
        source = self._monitor_source()
        template = self._monitor_template()

        self.assertIn('Check-In History', template)
        self.assertNotIn('24-hour Check-In Queue', template)
        self.assertIn('records.slice(0, 6)', source)
        self.assertNotIn('records.slice(0, 4)', source)

    def test_checkin_history_is_a_full_width_shell_section(self):
        root = ElementTree.fromstring(self._monitor_template())
        parent_by_child = {child: parent for parent in root.iter() for child in parent}
        history = next(
            element for element in root.iter()
            if 'o_kiosk_monitor_recent_section' in element.attrib.get('class', '').split()
        )

        self.assertIn(
            'o_kiosk_monitor_shell',
            parent_by_child[history].attrib.get('class', '').split(),
        )

    def test_checkin_history_grid_has_six_columns(self):
        stylesheet = self._monitor_stylesheet()

        self.assertIn(
            'grid-template-columns: repeat(6,minmax(0,1fr))',
            stylesheet,
        )

    def test_disabled_allow_gym_does_not_show_the_eligibility_hint(self):
        source = self._monitor_source()

        self.assertNotIn(
            'Allow Gym is available only to authorized front-desk staff '
            'with an eligible package.',
            source,
        )

    def test_dashboard_exposes_static_prototype_layout_regions(self):
        template = self._monitor_template()
        stylesheet = self._monitor_stylesheet()

        self.assertIn('o_monitor_dashboard_layout', template)
        self.assertIn('o_monitor_primary_area', template)
        self.assertNotIn('o_monitor_current_column', template)
        self.assertIn('o_monitor_summary_column', template)
        self.assertIn('o_monitor_footer', template)
        self.assertIn('View all check-ins', template)
        self.assertIn('o_monitor_dashboard_layout', stylesheet)
        self.assertIn('body:has(.o_kiosk_monitor_dashboard)', stylesheet)

    def test_latest_member_panel_uses_safe_prototype_detail_and_alert_regions(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()

        self.assertIn('o_monitor_latest_alert', source)
        self.assertIn("'Home Branch'", source)
        self.assertIn("'Next activity'", source)
        self.assertIn('o_monitor_latest_alert', stylesheet)

    def test_latest_member_panel_exposes_a_safe_invoice_band_for_authorized_o1_alerts(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()

        self.assertIn('o_monitor_latest_invoice_alert', source)
        self.assertIn('can_view_financial_details === true', source)
        self.assertIn('o_monitor_latest_invoice_alert', stylesheet)

    def test_front_desk_actions_are_embedded_beside_member_details(self):
        template = self._monitor_template()
        source = self._monitor_source()
        renderer = source[
            source.index('_renderLatestCheckin:') :
            source.index('_appendStateBadges:')
        ]

        self.assertNotIn('o_monitor_current_panel', template)
        self.assertNotIn('o_monitor_front_desk_actions', template)
        self.assertNotIn('_renderFrontDeskActions:', source)
        self.assertNotIn('this._renderFrontDeskActions();', source)
        self.assertIn('o_monitor_member_detail_actions', renderer)
        self.assertIn('o_monitor_embedded_actions', renderer)
        self.assertLess(
            renderer.index(".text('Front Desk Actions')"),
            renderer.index('this._appendActionArea'),
        )
        self.assertIn('this._appendActionArea($embeddedActions', renderer)

    def test_front_desk_action_section_is_hidden_when_no_action_exists(self):
        source = self._monitor_source()
        renderer = source[
            source.index('_renderLatestCheckin:') :
            source.index('_appendStateBadges:')
        ]

        self.assertIn("if (!$actionArea.children().length)", renderer)
        self.assertIn('$embeddedActions.remove()', renderer)
        self.assertNotIn(
            'No front desk action required for this check-in.',
            renderer,
        )

    def test_latest_member_card_renders_every_unresolved_alert_once(self):
        source = self._monitor_source()
        renderer = source[
            source.index('_renderLatestCheckin:') :
            source.index('_appendStateBadges:')
        ]

        self.assertIn('var unresolvedAlerts = _.filter', renderer)
        self.assertIn('_.each(unresolvedAlerts', renderer)
        self.assertNotIn('slice(0, 3)', renderer)
        self.assertIn('o_monitor_latest_alerts', renderer)
        self.assertIn('appendTo($card)', renderer)
        self.assertNotIn('Current Check-In Alerts', renderer)

    def test_member_card_alert_list_is_full_width_and_bounded(self):
        stylesheet = self._monitor_stylesheet()

        self.assertIn('.o_monitor_latest_alerts', stylesheet)
        self.assertIn('grid-column: 1 / -1', stylesheet)
        self.assertIn('.o_monitor_member_body', stylesheet)
        self.assertIn('.o_monitor_latest_alert_list', stylesheet)
        alert_list_rule = stylesheet[
            stylesheet.index('.o_monitor_latest_alert_list {') :
            stylesheet.index('.o_monitor_latest_alert_list .o_monitor_latest_alert')
        ]
        self.assertIn('grid-template-columns: 1fr', alert_list_rule)
        self.assertIn('max-height: 190px', stylesheet)
        self.assertIn('overflow: auto', stylesheet)

    def test_member_name_actions_metadata_alerts_and_ribbon_follow_compact_layout(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()
        renderer = source[
            source.index('_renderLatestCheckin:') :
            source.index('_appendStateBadges:')
        ]

        self.assertIn('o_monitor_member_body', renderer)
        self.assertIn('o_monitor_member_identity_details', renderer)
        self.assertIn("'Next Package Expiry'", renderer)
        self.assertIn('record.next_package_expiry', renderer)
        self.assertNotIn("'Check-In Type'", renderer)

        member_body_start = stylesheet.index('.o_monitor_member_body {')
        member_body_rule = stylesheet[
            member_body_start :
            stylesheet.index('.o_kiosk_monitor_meta_grid {', member_body_start)
        ]
        self.assertIn('grid-template-columns:', member_body_rule)
        self.assertIn('align-items: start', member_body_rule)
        self.assertIn('width: 100%', member_body_rule)

        card_rule = stylesheet[
            stylesheet.index('.o_kiosk_monitor_latest_card {', 10000) :
            stylesheet.index('.o_monitor_status_ribbon {', 10000)
        ]
        self.assertIn('align-content: start', card_rule)

        alert_rule = stylesheet[
            stylesheet.index('.o_monitor_latest_alerts {') :
            stylesheet.index('.o_monitor_latest_alert_list {')
        ]
        self.assertIn('align-self: start', alert_rule)
        self.assertIn('margin-top:', alert_rule)

        ribbon_rule = stylesheet[
            stylesheet.index('.o_monitor_status_ribbon {', 10000) :
            stylesheet.index('.o_monitor_status_ribbon_warning', 10000)
        ]
        self.assertIn('min-width: 110px', ribbon_rule)
        self.assertIn('font-size: 15px', ribbon_rule)
        self.assertIn('font-weight: 900', ribbon_rule)

    def test_metadata_spans_below_actions_and_latest_alert_copy_is_larger(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()
        renderer = source[
            source.index('_renderLatestCheckin:') :
            source.index('_appendStateBadges:')
        ]

        self.assertLess(
            renderer.index('this._appendActionArea($embeddedActions'),
            renderer.index('o_kiosk_monitor_meta_grid'),
        )
        self.assertIn('appendTo($memberBody)', renderer)

        meta_start = stylesheet.rindex('.o_kiosk_monitor_meta_grid {')
        meta_rule = stylesheet[
            meta_start : stylesheet.index('.o_kiosk_monitor_meta_item {', meta_start)
        ]
        self.assertIn('grid-column: 1 / -1', meta_rule)
        self.assertIn('gap: 38px 72px', meta_rule)

        alert_copy_start = stylesheet.index('.o_monitor_latest_alert strong {', 10000)
        alert_copy_rule = stylesheet[
            alert_copy_start : stylesheet.index('.o_monitor_latest_alerts {', alert_copy_start)
        ]
        self.assertIn('font-size: 1rem', alert_copy_rule)
        self.assertIn('font-size: .82rem', alert_copy_rule)

    def test_queue_rows_fallback_to_avatar_initials_when_images_are_missing(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()

        self.assertIn('o_monitor_avatar_fallback', source)
        self.assertIn('o_monitor_avatar_fallback', stylesheet)

    def test_branch_summary_derives_percentages_from_counts_without_trend_copy(self):
        source = self._monitor_source()

        self.assertIn('o_monitor_summary_percent', source)
        self.assertIn('formatSummaryPercent(counts.success, counts.total)', source)
        self.assertIn('return total ? ((count / total) * 100) : 0;', source)
        self.assertNotIn('vs yesterday', source)

    def test_presentation_exposes_status_classes_used_by_ribbons(self):
        source = self._monitor_source()

        self.assertIn("var status = 'warning'", source)
        self.assertIn("status = 'success'", source)
        self.assertIn("status = 'failed'", source)
        self.assertIn('status: status', source)
        self.assertIn('ribbonText: ribbonText', source)
        self.assertIn('.text(view.ribbonText)', source)

    def test_branch_summary_exposes_the_fixed_today_period_control(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()

        self.assertIn('o_monitor_summary_heading', source)
        self.assertIn("aria-label', 'Summary period'", source)
        self.assertIn("$('<option>').text('Today')", source)
        self.assertIn('width: 84px', stylesheet)
        self.assertIn('height: 34px', stylesheet)

    def test_desktop_geometry_matches_the_static_prototype_measurements(self):
        stylesheet = self._monitor_stylesheet()

        self.assertIn('min-height: 815.5px', stylesheet)
        self.assertIn('min-height: 232.5px', stylesheet)
        self.assertIn('height: 567px', stylesheet)
        self.assertIn('min-height: 145px', stylesheet)
        self.assertIn('min-height: 126px', stylesheet)
        self.assertIn('min-height: 110px', stylesheet)

    def test_ipad_air_landscape_fits_the_complete_prototype_canvas(self):
        stylesheet = self._monitor_stylesheet()

        self.assertIn(
            '@media (min-width: 1000px) and (max-width: 1200px) '
            'and (max-height: 900px) and (orientation: landscape)',
            stylesheet,
        )
        self.assertIn('--o-monitor-ipad-scale: .655', stylesheet)
        self.assertIn('width: 1536px', stylesheet)
        self.assertIn('transform: scale(var(--o-monitor-ipad-scale))', stylesheet)
        self.assertIn('transform-origin: top left', stylesheet)
        self.assertIn('height: 100vh', stylesheet)
        self.assertIn('overflow: hidden', stylesheet)

    def test_monitor_uses_local_toast_feedback_without_replacing_odoo_notifications(self):
        source = self._monitor_source()
        stylesheet = self._monitor_stylesheet()

        self.assertIn('_showMonitorToast', source)
        self.assertIn('o_monitor_toast', source)
        self.assertIn('o_monitor_toast', stylesheet)

    def test_dashboard_embeds_the_static_prototype_icon_sprite(self):
        template = self._monitor_template()

        self.assertIn('o_monitor_svg_sprite', template)
        self.assertIn('id="i-pin"', template)
        self.assertIn('id="i-refresh"', template)
        self.assertIn('id="i-run"', template)
        self.assertIn('id="i-gift"', template)

    @staticmethod
    def _monitor_source():
        return (
            Path(__file__).parents[1]
            / "static"
            / "src"
            / "js"
            / "monitor_mode.js"
        ).read_text(encoding="utf-8")

    @staticmethod
    def _monitor_template():
        return (
            Path(__file__).parents[1]
            / "static"
            / "src"
            / "xml"
            / "monitor_templates.xml"
        ).read_text(encoding="utf-8")

    @staticmethod
    def _monitor_stylesheet():
        return (
            Path(__file__).parents[1]
            / "static"
            / "src"
            / "css"
            / "monitor_style.css"
        ).read_text(encoding="utf-8")
