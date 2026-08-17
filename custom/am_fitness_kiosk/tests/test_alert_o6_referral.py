from datetime import timedelta

from odoo import fields
from odoo.tests.common import tagged

from .test_checkin_baseline import TestCheckinBaseline


@tagged("post_install", "-at_install")
class TestAlertO6Referral(TestCheckinBaseline):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.checkin = cls.env["member.checkin"].create(
            {
                "partner_id": cls.member.id,
                "company_id": cls.branch.id,
                "checkin_time": fields.Datetime.now(),
                "first_scan_at": fields.Datetime.now(),
                "business_date": fields.Date.today(),
            }
        )
        cls.other_member = cls.env["res.partner"].create(
            {"name": "Task 11 Referred Member"}
        )
        cls.rule = cls.env["referral.rule"].create(
            {
                "name": "Task 11 Referral Reward",
                "division": "fitness",
                "rule_type": "by_value",
            }
        )

    def _order(self, days_ago=0):
        return self.env["sale.order"].with_context(
            skip_am_pos_terminal_check=True
        ).create(
            {
                "partner_id": self.other_member.id,
                "date_order": fields.Datetime.now() - timedelta(days=days_ago),
            }
        )

    def _referrer_voucher(self, state="new", days_ago=0):
        return self.env["referral.voucher"].create(
            {
                "referrer_id": self.member.id,
                "new_member_id": self.other_member.id,
                "sale_id": self._order(days_ago).id,
                "referral_rule_id": self.rule.id,
                "date": fields.Date.today(),
                "state": state,
            }
        )

    def _member_voucher(self, state="new", days_ago=0):
        return self.env["referral.member.voucher"].create(
            {
                "new_member_id": self.member.id,
                "sale_id": self._order(days_ago).id,
                "referral_rule_id": self.rule.id,
                "date": fields.Date.today(),
                "state": state,
            }
        )

    def test_o6_evaluates_both_voucher_models_and_preserves_several_rewards(self):
        referrer_reward = self._referrer_voucher()
        member_reward = self._member_voucher()

        results = self.checkin._evaluate_o6_referral_rewards()

        self.assertEqual(len(results), 2)
        self.assertEqual(
            {result["source_model"] for result in results},
            {"referral.voucher", "referral.member.voucher"},
        )
        self.assertEqual(
            {result["source_res_id"] for result in results},
            {referrer_reward.id, member_reward.id},
        )
        for result in results:
            self.assertEqual(result["code"], "O6")
            self.assertEqual(
                set(result["safe_details"]),
                {"reward_label", "reward_status", "reward_expiry"},
            )
            self.assertEqual(result["safe_details"]["reward_status"], "available")
            self.assertNotIn("code", repr(result["safe_details"]).lower())

    def test_o6_excludes_redeemed_expired_cancelled_and_out_of_window_rewards(self):
        self._referrer_voucher(state="claimed")
        self._referrer_voucher(state="expired")
        self._member_voucher(state="cancelled")
        self._member_voucher(state="new", days_ago=31)

        self.assertEqual(self.checkin._evaluate_o6_referral_rewards(), [])

    def test_o6_occurrences_persist_without_redemption_secrets(self):
        rewards = self._referrer_voucher() | self._referrer_voucher()

        alerts = self.checkin._run_orange_alert_phase(
            "pre_effect",
            evaluators=(
                lambda checkin: checkin._evaluate_o6_referral_rewards(),
            ),
        )

        self.assertEqual(len(alerts), 2)
        self.assertEqual(set(alerts.mapped("source_res_id")), set(rewards.ids))
        for alert in alerts:
            self.assertEqual(alert.code, "O6")
            self.assertNotIn("voucher", repr(alert.safe_details).lower())
            self.assertNotIn("redemption", repr(alert.safe_details).lower())
