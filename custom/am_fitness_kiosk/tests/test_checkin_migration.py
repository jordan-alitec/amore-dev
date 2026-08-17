import ast
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from odoo import fields
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.am_fitness_kiosk.hooks import (
    _checkin_evidence_query,
    backfill_historical_kiosk_data,
)


ADDON_ROOT = Path(__file__).resolve().parents[1]


@tagged("post_install", "-at_install", "kiosk_migration")
class TestCheckinMigration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env["res.company"].create(
            {"name": "Migration UTC+8", "company_registry": "MIG8"}
        )
        cls.branch.partner_id.tz = "Asia/Kuala_Lumpur"
        cls.other_branch = cls.env["res.company"].create(
            {"name": "Migration UTC-5", "company_registry": "MIG5"}
        )
        cls.other_branch.partner_id.tz = "America/New_York"
        cls.member = cls._member("Migration Member", "MIG-ONE")
        cls.other_member = cls._member("Other Migration Member", "MIG-TWO")
        cls.env["ir.config_parameter"].sudo().set_param(
            "am_fitness.max_active_bookings", "10"
        )
        cls.now = fields.Datetime.from_string("2026-07-15 20:30:00")
        cls.product = cls.env["product.product"].create(
            {
                "name": "Migration Service",
                "detailed_type": "service",
                "am_type": "service",
                "division": "fitness",
                "package_qty": 20,
                "qty_unit": "entry",
            }
        )

    @classmethod
    def _member(cls, name, membership):
        return cls.env["res.partner"].create(
            {
                "name": name,
                "membership": membership,
                "customer_rank": 1,
                "tz": "UTC",
            }
        )

    def _package(self, member=None, marker=None):
        values = {
            "partner_id": (member or self.member).id,
            "product_id": self.product.id,
            "state": "valid",
            "purchase_date": fields.Date.from_string("2026-01-01"),
            "start_date": fields.Date.from_string("2026-01-01"),
            "expiry_date": fields.Date.from_string("2026-12-31"),
            "purchased_qty": 20,
            "qty": 20,
            "tendered_amount": 200,
        }
        if marker:
            values["first_usage_state"] = marker
        package = self.env["service.package"].create(values)
        if marker is None:
            self.env.cr.execute(
                """
                UPDATE service_package
                   SET first_usage_state = NULL,
                       first_used_at = NULL,
                       first_usage_type = NULL,
                       first_usage_checkin_id = NULL
                 WHERE id = %s
                """,
                [package.id],
            )
            package.invalidate_recordset()
        return package

    def _usage(
        self,
        package,
        *,
        when=None,
        state="used",
        qty=1,
        package_type="service",
        member=None,
        checkin=None,
    ):
        usage = self.env["package.usage"].create(
            {
                "partner_id": (member or package.partner_id).id,
                "package_type": package_type,
                "service_package_id": package.id if package_type == "service" else False,
                "start_datetime": when or self.now,
                "deduction_date": (when or self.now).date(),
                "qty": qty,
                "member_checkin_id": checkin.id if checkin else False,
            }
        )
        self.env.cr.execute(
            "UPDATE package_usage SET state = %s WHERE id = %s",
            [state, usage.id],
        )
        usage.invalidate_recordset()
        return usage

    def _historical_checkin(
        self,
        *,
        member=None,
        branch=None,
        checkin_type=None,
        result_code=None,
        when=None,
    ):
        when = when or self.now
        if checkin_type is None:
            checkin_type = {
                "CLASS_CHECKIN_SUCCESS": "class",
                "GYM_CHECKIN_SUCCESS": "gym",
                "PT_CHECKIN_SUCCESS": "pt",
            }.get(result_code)
        checkin = self.env["member.checkin"].create(
            {
                "partner_id": (member or self.member).id,
                "company_id": (branch or self.branch).id,
                "checkin_time": when,
                "state": "success" if result_code else "pending",
                "result_code": result_code,
                "checkin_type": checkin_type,
            }
        )
        if result_code is None:
            self.env.cr.execute(
                """
                UPDATE member_checkin
                   SET checkin_uuid = NULL,
                       first_scan_at = NULL,
                       completed_at = NULL,
                       business_date = NULL,
                       allow_gym_state = NULL,
                       version = NULL,
                       sync_sequence = NULL
                 WHERE id = %s
                """,
                [checkin.id],
            )
            checkin.invalidate_recordset()
        return checkin

    def _link_class_checkin(self, checkin, booking):
        self.env.cr.execute(
            "INSERT INTO member_checkin_class_booking_rel (checkin_id, class_booking_id) VALUES (%s, %s)",
            [checkin.id, booking.id],
        )

    def test_rollout_audit_lists_every_resultless_candidate_before_backfill(self):
        ambiguous = self._historical_checkin()
        conclusive = self._historical_checkin(checkin_type="gym")
        terminal = self._historical_checkin(result_code="GYM_CHECKIN_SUCCESS")
        query = _checkin_evidence_query(
            "therapy_order_id" in self.env["package.usage"]._fields
        )

        self.env.cr.execute(query, [0, 1000])
        candidates = {row["id"]: row for row in self.env.cr.dictfetchall()}

        self.assertIn(ambiguous.id, candidates)
        self.assertIn(conclusive.id, candidates)
        self.assertNotIn(terminal.id, candidates)
        self.assertIsNone(candidates[ambiguous.id]["gym_effect_at"])
        self.assertFalse(candidates[ambiguous.id]["wellness_effect"])
        self.assertIsNone(candidates[ambiguous.id]["package_effect_at"])

    def _class_booking(
        self,
        member=None,
        state="attended",
        checked_at=None,
        package=None,
        branch=None,
    ):
        branch = branch or self.branch
        package = package or self._package(member=member, marker="unknown")
        fitness_class = self.env["fitness.class"].create(
            {
                "name": "Migration Class",
                "code": "MIG-%s" % self.env["fitness.class"].search_count([]),
                "company_id": branch.id,
            }
        )
        studio = self.env["branch.studio"].create(
            {
                "name": "Migration Studio %s" % fitness_class.id,
                "company_id": branch.id,
                "spot_max": 20,
            }
        )
        schedule = self.env["class.schedule"].create(
            {
                "class_id": fitness_class.id,
                "studio_id": studio.id,
                "company_id": branch.id,
                "start_datetime": self.now,
                "end_datetime": self.now + timedelta(hours=1),
                "state": "completed",
                "class_period_type": "normal",
            }
        )
        return self.env["class.booking"].create(
            {
                "partner_id": (member or self.member).id,
                "class_schedule_id": schedule.id,
                "company_id": branch.id,
                "state": state,
                "member_check_in_time": checked_at,
                "service_package_id": package.id,
            }
        )

    def _trainer_booking(
        self, member=None, state="checked_in", checked_at=None, branch=None
    ):
        branch = branch or self.branch
        start = self.now + timedelta(hours=2)
        booking_model = self.env["trainer.booking"].with_company(branch)
        with patch.object(
            type(booking_model),
            "_validate_partner_package_requirements",
            return_value=None,
        ):
            return booking_model.create(
                {
                    "partner_id": (member or self.member).id,
                    "datetime_start": start,
                    "datetime_end": start + timedelta(hours=1),
                    "company_id": branch.id,
                    "state": state,
                    "member_checkin_time": checked_at,
                }
            )

    def _service_booking(self, member=None, state="checked_in", branch=None):
        branch = branch or self.branch
        return self.env["service.booking"].create(
            {
                "partner_id": (member or self.member).id,
                "datetime_start": self.now,
                "datetime_end": self.now + timedelta(hours=1),
                "booking_date": self.now.date(),
                "company_id": branch.id,
                "state": state,
            }
        )

    def test_mixed_direct_effects_classify_only_conclusive_owned_history(self):
        gym = self._historical_checkin()
        gym_log = self.env["gym.entry.log"].create(
            {
                "partner_id": self.member.id,
                "branch_id": self.branch.id,
                "entry_time": self.now + timedelta(minutes=1),
            }
        )
        self.env.cr.execute(
            "UPDATE member_checkin SET gym_entry_log_id = %s WHERE id = %s",
            [gym_log.id, gym.id],
        )
        gym_without_timestamp = self._historical_checkin()
        gym_without_timestamp_log = self.env["gym.entry.log"].create(
            {
                "partner_id": self.member.id,
                "branch_id": self.branch.id,
                "entry_time": False,
            }
        )
        self.env.cr.execute(
            "UPDATE member_checkin SET gym_entry_log_id = %s WHERE id = %s",
            [gym_without_timestamp_log.id, gym_without_timestamp.id],
        )

        klass = self._historical_checkin()
        class_booking = self._class_booking(checked_at=self.now + timedelta(minutes=2))
        self.env.cr.execute(
            "INSERT INTO member_checkin_class_booking_rel (checkin_id, class_booking_id) VALUES (%s, %s)",
            [klass.id, class_booking.id],
        )

        pt = self._historical_checkin()
        trainer_booking = self._trainer_booking(checked_at=self.now + timedelta(minutes=3))
        self.env.cr.execute(
            "INSERT INTO member_checkin_trainer_booking_rel (checkin_id, trainer_booking_id) VALUES (%s, %s)",
            [pt.id, trainer_booking.id],
        )

        wellness = self._historical_checkin()
        service_booking = self._service_booking()
        self.env.cr.execute(
            "UPDATE member_checkin SET service_booking_id = %s WHERE id = %s",
            [service_booking.id, wellness.id],
        )

        package_member = self._member("Package Effect Member", "MIG-PACKAGE-EFFECT")
        package_only = self._historical_checkin(
            member=package_member, checkin_type="class"
        )
        package = self._package(member=package_member)
        linked_usage = self._usage(package, checkin=package_only)
        self.env.cr.execute(
            "INSERT INTO member_checkin_package_usage_rel (checkin_id, package_usage_id) VALUES (%s, %s)",
            [package_only.id, linked_usage.id],
        )
        package_booking = self._class_booking(
            member=package_member,
            package=package,
            state="attended",
            checked_at=self.now + timedelta(minutes=4),
        )
        self.env.cr.execute(
            "UPDATE class_booking SET package_usage_id = %s WHERE id = %s",
            [linked_usage.id, package_booking.id],
        )

        cross_company = self._historical_checkin(branch=self.other_branch)
        wrong_log = self.env["gym.entry.log"].create(
            {"partner_id": self.other_member.id, "entry_time": self.now}
        )
        self.env.cr.execute(
            "UPDATE member_checkin SET gym_entry_log_id = %s WHERE id = %s",
            [wrong_log.id, cross_company.id],
        )
        ambiguous_member = self._member("Ambiguous Member", "MIG-AMB")
        ambiguous = self._historical_checkin(member=ambiguous_member)
        unprocessed = self._class_booking(
            member=ambiguous_member, state="booked", checked_at=None
        )
        self.env.cr.execute(
            "INSERT INTO member_checkin_class_booking_rel (checkin_id, class_booking_id) VALUES (%s, %s)",
            [ambiguous.id, unprocessed.id],
        )

        counts = backfill_historical_kiosk_data(self.env, batch_size=2)

        self.assertGreaterEqual(counts["checkins_success"], 6)
        self.assertGreaterEqual(counts["checkins_unknown"], 2)
        expected = {
            gym.id: ("success", "LEGACY_SUCCESS", "gym"),
            gym_without_timestamp.id: ("success", "LEGACY_SUCCESS", "gym"),
            klass.id: ("success", "LEGACY_SUCCESS", "class"),
            pt.id: ("success", "LEGACY_SUCCESS", "pt"),
            wellness.id: ("success", "LEGACY_SUCCESS", "wellness"),
            package_only.id: ("success", "LEGACY_SUCCESS", "class"),
            cross_company.id: ("legacy", "LEGACY_UNKNOWN", False),
            ambiguous.id: ("legacy", "LEGACY_UNKNOWN", False),
        }
        for checkin in gym | gym_without_timestamp | klass | pt | wellness | package_only | cross_company | ambiguous:
            checkin.invalidate_recordset()
            self.assertEqual(
                (checkin.state, checkin.result_code, checkin.checkin_type),
                expected[checkin.id],
            )
            self.assertTrue(checkin.checkin_uuid)
            self.assertEqual(checkin.first_scan_at, self.now)
            self.assertEqual(checkin.allow_gym_state, "none")
            self.assertFalse(checkin.origin_block_code)
            self.assertEqual(checkin.version, 1)
            self.assertTrue(checkin.sync_sequence)
        self.assertEqual(gym.business_date, fields.Date.from_string("2026-07-16"))
        self.assertEqual(cross_company.business_date, fields.Date.from_string("2026-07-15"))
        self.assertEqual(gym.completed_at, gym_log.entry_time)
        self.assertEqual(gym_without_timestamp.completed_at, self.now)
        self.assertEqual(klass.completed_at, class_booking.member_check_in_time)
        self.assertEqual(pt.completed_at, trainer_booking.member_checkin_time)
        self.assertEqual(wellness.completed_at, wellness.checkin_time)
        self.assertFalse(cross_company.completed_at)

    def test_same_member_wrong_branch_effects_remain_unknown(self):
        candidates = self.env["member.checkin"]

        gym = self._historical_checkin()
        wrong_log = self.env["gym.entry.log"].with_company(
            self.other_branch
        ).create({"partner_id": self.member.id, "entry_time": self.now})
        self.env.cr.execute(
            "UPDATE member_checkin SET gym_entry_log_id = %s WHERE id = %s",
            [wrong_log.id, gym.id],
        )
        candidates |= gym

        klass = self._historical_checkin()
        wrong_class = self._class_booking(
            branch=self.other_branch, checked_at=self.now
        )
        self._link_class_checkin(klass, wrong_class)
        candidates |= klass

        pt = self._historical_checkin()
        wrong_pt = self._trainer_booking(
            branch=self.other_branch, checked_at=self.now
        )
        self.env.cr.execute(
            "INSERT INTO member_checkin_trainer_booking_rel "
            "(checkin_id, trainer_booking_id) VALUES (%s, %s)",
            [pt.id, wrong_pt.id],
        )
        candidates |= pt

        wellness = self._historical_checkin()
        wrong_service = self._service_booking(branch=self.other_branch)
        self.env.cr.execute(
            "UPDATE member_checkin SET service_booking_id = %s WHERE id = %s",
            [wrong_service.id, wellness.id],
        )
        candidates |= wellness

        for effect_type in ("class", "pt", "wellness", "gym"):
            effect_member = self._member(
                "Wrong Branch %s Member" % effect_type,
                "MIG-WRONG-%s" % effect_type.upper(),
            )
            checkin = self._historical_checkin(
                member=effect_member, checkin_type=effect_type
            )
            package = self._package(member=effect_member, marker="unknown")
            usage = self._usage(package, checkin=checkin)
            self.env.cr.execute(
                "INSERT INTO member_checkin_package_usage_rel "
                "(checkin_id, package_usage_id) VALUES (%s, %s)",
                [checkin.id, usage.id],
            )
            if effect_type == "class":
                booking = self._class_booking(
                    member=effect_member,
                    branch=self.other_branch,
                    checked_at=self.now,
                    package=package,
                )
                self.env.cr.execute(
                    "UPDATE class_booking SET package_usage_id = %s WHERE id = %s",
                    [usage.id, booking.id],
                )
            elif effect_type == "pt":
                booking = self._trainer_booking(
                    member=effect_member,
                    branch=self.other_branch,
                    checked_at=self.now,
                )
                self.env.cr.execute(
                    "UPDATE package_usage SET pt_booking_id = %s WHERE id = %s",
                    [booking.id, usage.id],
                )
            elif effect_type == "wellness":
                therapy = self.env["therapy.order"].with_company(
                    self.other_branch
                ).create(
                    {
                        "name": "MIG-WRONG-%s" % checkin.id,
                        "partner_id": effect_member.id,
                        "date": self.now,
                        "company_id": self.other_branch.id,
                    }
                )
                self.env.cr.execute(
                    "UPDATE package_usage SET therapy_order_id = %s WHERE id = %s",
                    [therapy.id, usage.id],
                )
            else:
                self.env.cr.execute(
                    """
                    INSERT INTO gym_usage
                        (partner_id, service_package_id, package_usage_id, state,
                         company_id, create_uid, write_uid, create_date, write_date)
                    VALUES (%s, %s, %s, 'used', %s, %s, %s, NOW(), NOW())
                    """,
                    [
                        effect_member.id,
                        package.id,
                        usage.id,
                        self.other_branch.id,
                        self.env.uid,
                        self.env.uid,
                    ],
                )
            candidates |= checkin

        backfill_historical_kiosk_data(self.env, batch_size=2)

        for checkin in candidates:
            checkin.invalidate_recordset()
            self.assertEqual(checkin.state, "legacy")
            self.assertEqual(checkin.result_code, "LEGACY_UNKNOWN")
            self.assertFalse(checkin.completed_at)

    def test_package_history_uses_earliest_reliable_use_and_never_infers_unused(self):
        kiosk_origin = self._historical_checkin(result_code="GYM_CHECKIN_SUCCESS")
        used = self._package()
        later = self._usage(used, when=self.now, checkin=kiosk_origin)
        earlier = self._usage(
            used,
            when=self.now - timedelta(days=3),
            checkin=kiosk_origin,
        )
        self.env.cr.execute(
            """
            INSERT INTO gym_usage
                (partner_id, service_package_id, package_usage_id, state, company_id,
                 create_uid, write_uid, create_date, write_date)
            VALUES (%s, %s, %s, 'used', %s, %s, %s, NOW(), NOW())
            """,
            [
                self.member.id,
                used.id,
                earlier.id,
                self.branch.id,
                self.env.uid,
                self.env.uid,
            ],
        )
        unknown = self._package()
        self._usage(unknown, state="draft")
        self._usage(unknown, qty=0)
        self._usage(unknown, state="cancelled")
        explicit_unused = self._package(marker="unused")
        explicit_unknown = self._package(marker="unknown")
        explicit_used = self._package(marker="used")
        explicit_used.write(
            {"first_used_at": self.now, "first_usage_type": "wellness"}
        )

        counts = backfill_historical_kiosk_data(self.env, batch_size=1)

        self.assertGreaterEqual(counts["packages_used"], 1)
        self.assertGreaterEqual(counts["packages_unknown"], 1)
        used.invalidate_recordset()
        unknown.invalidate_recordset()
        self.assertEqual(used.first_usage_state, "used")
        self.assertEqual(used.first_used_at, earlier.start_datetime)
        self.assertEqual(used.first_usage_type, "gym")
        self.assertEqual(used.first_usage_checkin_id, kiosk_origin)
        self.assertEqual(unknown.first_usage_state, "unknown")
        self.assertFalse(unknown.first_used_at)
        self.assertFalse(unknown.first_usage_type)
        self.assertFalse(unknown.first_usage_checkin_id)
        self.assertEqual(explicit_unused.first_usage_state, "unused")
        self.assertEqual(explicit_unknown.first_usage_state, "unknown")
        self.assertEqual(
            (explicit_used.first_usage_state, explicit_used.first_used_at, explicit_used.first_usage_type),
            ("used", self.now, "wellness"),
        )
        self.assertNotEqual(later.id, earlier.id)

    def test_usage_provenance_requires_each_concrete_origin_branch(self):
        expected = {}
        cases = [
            (usage_type, checkin_branch, should_retain)
            for usage_type in ("pt", "wellness", "class", "gym")
            for checkin_branch, should_retain in (
                (self.other_branch, False),
                (self.branch, True),
            )
        ]
        for offset, (usage_type, checkin_branch, should_retain) in enumerate(cases):
            member = self._member(
                "Package Provenance %s %s" % (usage_type, offset),
                "MIG-PACKAGE-PROVENANCE-%s-%s" % (usage_type, offset),
            )
            package = self._package(member=member)
            checked_at = self.now - timedelta(hours=offset + 1)
            checkin = self._historical_checkin(
                member=member,
                branch=checkin_branch,
                result_code="GYM_CHECKIN_SUCCESS",
                when=checked_at,
            )
            usage = self._usage(
                package,
                when=checked_at,
                checkin=checkin,
            )
            if usage_type == "pt":
                booking = self._trainer_booking(member=member, branch=self.branch)
                self.env.cr.execute(
                    "UPDATE package_usage SET pt_booking_id = %s WHERE id = %s",
                    [booking.id, usage.id],
                )
            elif usage_type == "wellness":
                therapy = self.env["therapy.order"].with_company(self.branch).create(
                    {
                        "name": "MIG-PACKAGE-PROVENANCE-%s" % usage.id,
                        "partner_id": member.id,
                        "date": checked_at,
                        "company_id": self.branch.id,
                    }
                )
                self.env.cr.execute(
                    "UPDATE package_usage SET therapy_order_id = %s WHERE id = %s",
                    [therapy.id, usage.id],
                )
            elif usage_type == "class":
                booking = self._class_booking(
                    member=member,
                    package=package,
                    branch=self.branch,
                    checked_at=checked_at + timedelta(minutes=1),
                )
                self.env.cr.execute(
                    "UPDATE class_booking SET package_usage_id = %s WHERE id = %s",
                    [usage.id, booking.id],
                )
            else:
                self.env.cr.execute(
                    """
                    INSERT INTO gym_usage
                        (partner_id, service_package_id, package_usage_id, state,
                         company_id, create_uid, write_uid, create_date, write_date)
                    VALUES (%s, %s, %s, 'used', %s, %s, %s, NOW(), NOW())
                    """,
                    [
                        member.id,
                        package.id,
                        usage.id,
                        self.branch.id,
                        self.env.uid,
                        self.env.uid,
                    ],
                )
            expected[package.id] = (
                checked_at,
                usage_type,
                checkin.id if should_retain else False,
            )

        backfill_historical_kiosk_data(self.env, batch_size=2)

        for package in self.env["service.package"].browse(expected):
            package.invalidate_recordset()
            checked_at, usage_type, expected_checkin_id = expected[package.id]
            with self.subTest(usage_type=usage_type, package=package.id):
                self.assertEqual(package.first_usage_state, "used")
                self.assertEqual(package.first_used_at, checked_at)
                self.assertEqual(package.first_usage_type, usage_type)
                self.assertEqual(
                    package.first_usage_checkin_id.id,
                    expected_checkin_id,
                )

    def test_class_fallback_provenance_requires_booking_branch(self):
        packages = self.env["service.package"]
        expected_checkins = {}
        for branch, should_retain in (
            (self.other_branch, False),
            (self.branch, True),
        ):
            member = self._member(
                "Class Branch Provenance %s" % branch.id,
                "MIG-CLASS-BRANCH-%s" % branch.id,
            )
            package = self._package(member=member)
            checked_at = self.now - timedelta(days=branch.id % 5 + 1)
            booking = self._class_booking(
                member=member,
                package=package,
                branch=self.branch,
                checked_at=checked_at,
            )
            checkin = self._historical_checkin(
                member=member,
                branch=branch,
                checkin_type="class",
                result_code="CLASS_CHECKIN_SUCCESS",
                when=checked_at,
            )
            checkin._write_lifecycle_values({"first_scan_at": checked_at})
            self._link_class_checkin(checkin, booking)
            expected_checkins[package.id] = checkin.id if should_retain else False
            packages |= package

        backfill_historical_kiosk_data(self.env, batch_size=1)

        packages.invalidate_recordset()
        for package in packages:
            self.assertEqual(package.first_usage_state, "used")
            self.assertEqual(package.first_usage_type, "class")
            self.assertEqual(
                package.first_usage_checkin_id.id,
                expected_checkins[package.id],
            )

    def test_class_attendance_without_usage_marks_reliable_first_use(self):
        member = self._member("Class History Member", "MIG-CLASS-HISTORY")
        package = self._package(member=member)
        checked_at = self.now - timedelta(days=5)
        booking = self._class_booking(
            member=member,
            package=package,
            state="show_up",
            checked_at=checked_at,
        )
        checkin = self._historical_checkin(
            member=member,
            checkin_type="class",
            result_code="CLASS_CHECKIN_SUCCESS",
        )
        self._link_class_checkin(checkin, booking)

        self.assertFalse(booking.package_usage_id)
        backfill_historical_kiosk_data(self.env, batch_size=1)

        package.invalidate_recordset()
        self.assertEqual(package.first_usage_state, "used")
        self.assertEqual(package.first_used_at, checked_at)
        self.assertEqual(package.first_usage_type, "class")
        self.assertFalse(package.first_usage_checkin_id)

    def test_exact_matching_class_origin_retains_checkin_provenance(self):
        member = self._member("Exact Class Origin", "MIG-CLASS-ORIGIN")
        package = self._package(member=member)
        checked_at = self.now - timedelta(days=7)
        booking = self._class_booking(
            member=member,
            package=package,
            state="attended",
            checked_at=checked_at,
        )
        modern = self._historical_checkin(
            member=member,
            checkin_type="class",
            result_code="CLASS_CHECKIN_SUCCESS",
            when=checked_at,
        )
        modern._write_lifecycle_values({"first_scan_at": checked_at})
        self._link_class_checkin(modern, booking)

        legacy_member = self._member(
            "Exact Legacy Class Origin", "MIG-CLASS-LEGACY-ORIGIN"
        )
        legacy_package = self._package(member=legacy_member)
        legacy_time = checked_at - timedelta(days=1)
        legacy_booking = self._class_booking(
            member=legacy_member,
            package=legacy_package,
            state="show_up",
            checked_at=legacy_time,
        )
        legacy = self._historical_checkin(
            member=legacy_member,
            when=legacy_time,
        )
        self._link_class_checkin(legacy, legacy_booking)

        backfill_historical_kiosk_data(self.env, batch_size=1)

        package.invalidate_recordset()
        legacy_package.invalidate_recordset()
        legacy.invalidate_recordset()
        self.assertEqual(package.first_usage_checkin_id, modern)
        self.assertEqual(legacy.result_code, "LEGACY_SUCCESS")
        self.assertEqual(legacy.first_scan_at, legacy_time)
        self.assertEqual(legacy_package.first_usage_checkin_id, legacy)

    def test_uncertain_class_links_keep_use_but_clear_checkin_provenance(self):
        packages = self.env["service.package"]

        later_member = self._member("Later Class Scan", "MIG-CLASS-LATER")
        later_package = self._package(member=later_member)
        later_time = self.now - timedelta(days=8)
        later_booking = self._class_booking(
            member=later_member,
            package=later_package,
            state="show_up",
            checked_at=later_time,
        )
        later = self._historical_checkin(
            member=later_member,
            checkin_type="class",
            result_code="CLASS_CHECKIN_SUCCESS",
            when=self.now,
        )
        self._link_class_checkin(later, later_booking)
        packages |= later_package

        no_link_member = self._member("No Linked Class Scan", "MIG-CLASS-NOLINK")
        no_link_package = self._package(member=no_link_member)
        no_link_time = self.now - timedelta(days=9)
        self._class_booking(
            member=no_link_member,
            package=no_link_package,
            state="attended",
            checked_at=no_link_time,
        )
        packages |= no_link_package

        multiple_member = self._member(
            "Multiple Linked Class Scans", "MIG-CLASS-MULTI"
        )
        multiple_package = self._package(member=multiple_member)
        multiple_time = self.now - timedelta(days=10)
        multiple_booking = self._class_booking(
            member=multiple_member,
            package=multiple_package,
            state="show_up",
            checked_at=multiple_time,
        )
        for sequence in range(2):
            candidate = self._historical_checkin(
                member=multiple_member,
                checkin_type="class",
                result_code="CLASS_CHECKIN_SUCCESS",
                when=multiple_time,
            )
            candidate._write_lifecycle_values({"first_scan_at": multiple_time})
            self._link_class_checkin(candidate, multiple_booking)
        packages |= multiple_package

        owner = self._member("Cross Owner Class", "MIG-CLASS-CROSS-OWNER")
        other = self._member("Cross Owner Scan", "MIG-CLASS-CROSS-SCAN")
        cross_package = self._package(member=owner)
        cross_time = self.now - timedelta(days=11)
        cross_booking = self._class_booking(
            member=owner,
            package=cross_package,
            state="attended",
            checked_at=cross_time,
        )
        cross_checkin = self._historical_checkin(
            member=other,
            checkin_type="class",
            result_code="CLASS_CHECKIN_SUCCESS",
            when=cross_time,
        )
        cross_checkin._write_lifecycle_values({"first_scan_at": cross_time})
        self._link_class_checkin(cross_checkin, cross_booking)
        packages |= cross_package

        incompatible_member = self._member(
            "Incompatible Class Scan", "MIG-CLASS-INCOMPATIBLE"
        )
        incompatible_package = self._package(member=incompatible_member)
        incompatible_time = self.now - timedelta(days=12)
        incompatible_booking = self._class_booking(
            member=incompatible_member,
            package=incompatible_package,
            state="show_up",
            checked_at=incompatible_time,
        )
        incompatible = self._historical_checkin(
            member=incompatible_member,
            checkin_type="gym",
            result_code="GYM_CHECKIN_SUCCESS",
            when=incompatible_time,
        )
        incompatible._write_lifecycle_values(
            {"first_scan_at": incompatible_time}
        )
        self._link_class_checkin(incompatible, incompatible_booking)
        packages |= incompatible_package

        expected_times = {
            later_package.id: later_time,
            no_link_package.id: no_link_time,
            multiple_package.id: multiple_time,
            cross_package.id: cross_time,
            incompatible_package.id: incompatible_time,
        }
        backfill_historical_kiosk_data(self.env, batch_size=2)

        packages.invalidate_recordset()
        for package in packages:
            self.assertEqual(package.first_usage_state, "used")
            self.assertEqual(package.first_usage_type, "class")
            self.assertEqual(package.first_used_at, expected_times[package.id])
            self.assertFalse(package.first_usage_checkin_id)

    def test_unreliable_class_history_never_infers_first_use(self):
        packages = self.env["service.package"]
        for sequence, (state, checked_at) in enumerate(
            (
                ("booked", self.now),
                ("waiting_list", self.now),
                ("forfeited", self.now),
                ("cancelled", self.now),
                ("show_up", None),
            ),
            start=1,
        ):
            member = self._member(
                "Unreliable Class Member %s" % sequence,
                "MIG-CLASS-BAD-%s" % sequence,
            )
            package = self._package(member=member)
            self._class_booking(
                member=member,
                package=package,
                state=state,
                checked_at=checked_at,
            )
            packages |= package

        owner = self._member("Class Package Owner", "MIG-CLASS-OWNER")
        attendee = self._member("Class Shared Attendee", "MIG-CLASS-SHARED")
        wrong_owner_package = self._package(member=owner)
        wrong_owner_package.shared_partner_ids = attendee
        attendee_package = self._package(member=attendee, marker="unknown")
        wrong_owner_booking = self._class_booking(
            member=attendee,
            package=attendee_package,
            state="attended",
            checked_at=self.now,
        )
        self.env.cr.execute(
            "UPDATE class_booking SET service_package_id = %s WHERE id = %s",
            [wrong_owner_package.id, wrong_owner_booking.id],
        )
        packages |= wrong_owner_package

        ambiguous_member = self._member(
            "Ambiguous Class Package Member", "MIG-CLASS-AMBIGUOUS"
        )
        ambiguous_package = self._package(member=ambiguous_member)
        directly_linked_package = self._package(
            member=ambiguous_member,
            marker="unknown",
        )
        self._class_booking(
            member=ambiguous_member,
            package=directly_linked_package,
            state="show_up",
            checked_at=self.now,
        )
        packages |= ambiguous_package

        backfill_historical_kiosk_data(self.env, batch_size=2)

        packages.invalidate_recordset()
        self.assertEqual(set(packages.mapped("first_usage_state")), {"unknown"})
        self.assertFalse(any(packages.mapped("first_used_at")))
        self.assertFalse(any(packages.mapped("first_usage_type")))
        self.assertFalse(any(packages.mapped("first_usage_checkin_id")))

    def test_earliest_reliable_class_or_usage_source_wins_deterministically(self):
        class_member = self._member("Class First Member", "MIG-CLASS-FIRST")
        class_first = self._package(member=class_member)
        class_time = self.now - timedelta(days=4)
        class_booking = self._class_booking(
            member=class_member,
            package=class_first,
            state="attended",
            checked_at=class_time,
        )
        class_checkin = self._historical_checkin(
            member=class_member,
            checkin_type="class",
            result_code="CLASS_CHECKIN_SUCCESS",
        )
        self._link_class_checkin(class_checkin, class_booking)
        self._usage(class_first, when=self.now - timedelta(days=1))

        usage_member = self._member("Usage First Member", "MIG-USAGE-FIRST")
        usage_first = self._package(member=usage_member)
        usage_checkin = self._historical_checkin(
            member=usage_member,
            result_code="GYM_CHECKIN_SUCCESS",
        )
        usage_time = self.now - timedelta(days=6)
        self._usage(
            usage_first,
            when=usage_time,
            checkin=usage_checkin,
        )
        self._class_booking(
            member=usage_member,
            package=usage_first,
            state="show_up",
            checked_at=self.now - timedelta(days=2),
        )

        backfill_historical_kiosk_data(self.env, batch_size=1)

        class_first.invalidate_recordset()
        usage_first.invalidate_recordset()
        self.assertEqual(
            (
                class_first.first_used_at,
                class_first.first_usage_type,
                class_first.first_usage_checkin_id,
            ),
            (class_time, "class", self.env["member.checkin"]),
        )
        self.assertEqual(
            (
                usage_first.first_used_at,
                usage_first.first_usage_type,
                usage_first.first_usage_checkin_id,
            ),
            (usage_time, "other", usage_checkin),
        )

    def test_small_batches_are_idempotent_and_do_not_publish_or_mutate_effects(self):
        checkins = self.env["member.checkin"]
        packages = self.env["service.package"]
        usages = self.env["package.usage"]
        logs = self.env["gym.entry.log"]
        for offset in range(7):
            checkin = self._historical_checkin()
            package = self._package()
            usage = self._usage(package, when=self.now + timedelta(minutes=offset))
            log = self.env["gym.entry.log"].create(
                {
                    "partner_id": self.member.id,
                    "branch_id": self.branch.id,
                    "entry_time": self.now + timedelta(minutes=offset),
                }
            )
            self.env.cr.execute(
                "UPDATE member_checkin SET gym_entry_log_id = %s WHERE id = %s",
                [log.id, checkin.id],
            )
            checkins |= checkin
            packages |= package
            usages |= usage
            logs |= log
        source_before = {
            "usage": [(row.id, row.state, row.qty, row.service_package_id.id) for row in usages],
            "logs": [(row.id, row.partner_id.id, row.entry_time) for row in logs],
            "package_qty": [(row.id, row.qty) for row in packages],
            "relations": self._relation_rows(),
            "alerts": self.env["member.checkin.alert"].search_count([]),
            "mail": self.env["mail.message"].search_count([]),
        }
        bus_type = type(self.env["bus.bus"])
        checkin_type = type(self.env["member.checkin"])

        with patch.object(bus_type, "_sendone", autospec=True) as sendone, patch.object(
            checkin_type, "_publish_monitor_invalidation", autospec=True
        ) as publish, patch.object(
            checkin_type, "_record_o5_first_package_use", autospec=True
        ) as o5:
            first = backfill_historical_kiosk_data(self.env, batch_size=2)
            snapshot = self._target_rows(checkins, packages)
            second = backfill_historical_kiosk_data(self.env, batch_size=2)

        self.assertGreaterEqual(first["checkins_success"], 7)
        self.assertGreaterEqual(first["packages_used"], 7)
        self.assertEqual(second, {
            "checkins_success": 0,
            "checkins_unknown": 0,
            "packages_used": 0,
            "packages_unknown": 0,
        })
        self.assertEqual(self._target_rows(checkins, packages), snapshot)
        self.assertEqual(
            {
                "usage": [(row.id, row.state, row.qty, row.service_package_id.id) for row in usages],
                "logs": [(row.id, row.partner_id.id, row.entry_time) for row in logs],
                "package_qty": [(row.id, row.qty) for row in packages],
                "relations": self._relation_rows(),
                "alerts": self.env["member.checkin.alert"].search_count([]),
                "mail": self.env["mail.message"].search_count([]),
            },
            source_before,
        )
        sendone.assert_not_called()
        publish.assert_not_called()
        o5.assert_not_called()

    def _relation_rows(self):
        result = {}
        for table in (
            "member_checkin_class_booking_rel",
            "member_checkin_trainer_booking_rel",
            "member_checkin_package_usage_rel",
        ):
            self.env.cr.execute("SELECT * FROM %s ORDER BY 1, 2" % table)
            result[table] = self.env.cr.fetchall()
        return result

    @staticmethod
    def _target_rows(checkins, packages):
        checkins.invalidate_recordset()
        packages.invalidate_recordset()
        return (
            [
                (
                    row.id,
                    row.state,
                    row.result_code,
                    row.checkin_type,
                    row.checkin_uuid,
                    row.sync_sequence,
                )
                for row in checkins
            ],
            [
                (
                    row.id,
                    row.first_usage_state,
                    row.first_used_at,
                    row.first_usage_type,
                    row.first_usage_checkin_id.id,
                )
                for row in packages
            ],
        )

    def test_existing_terminal_records_and_audit_fields_remain_unchanged(self):
        checkin = self._historical_checkin(result_code="CLASS_CHECKIN_SUCCESS")
        checkin._write_lifecycle_values(
            {
                "request_id": "96fbd514-967f-4eb6-b98b-e2b129b995ab",
                "remarks": "preserved audit",
                "completed_at": self.now,
            }
        )
        before = checkin.read()[0]

        backfill_historical_kiosk_data(self.env, batch_size=1)

        checkin.invalidate_recordset()
        self.assertEqual(checkin.read()[0], before)


@tagged("post_install", "-at_install", "kiosk_migration")
class TestMigrationLifecycleAndRetention(TransactionCase):
    def test_manifest_and_versioned_runner_share_the_install_safe_hook(self):
        manifest = ast.literal_eval((ADDON_ROOT / "__manifest__.py").read_text())
        version = manifest["version"]
        runner = ADDON_ROOT / "migrations" / version / "post-migrate.py"

        self.assertEqual(manifest["post_init_hook"], "post_init_hook")
        self.assertTrue(runner.is_file())
        self.assertIn("backfill_historical_kiosk_data", runner.read_text())
        self.assertIn("post_init_hook", (ADDON_ROOT / "__init__.py").read_text())

    def test_migration_has_no_destructive_or_effectful_entry_points(self):
        sources = [
            (ADDON_ROOT / "hooks.py").read_text(),
            *[
                path.read_text()
                for path in (ADDON_ROOT / "migrations").glob("*/post-migrate.py")
            ],
        ]
        forbidden = (
            "DELETE FROM",
            ".unlink(",
            "button_confirm",
            "button_cancel",
            "_transition(",
            "_sendone(",
            "_mark_first_use",
            "_mark_and_evaluate_first_use",
            ".commit(",
        )
        for source in sources:
            for token in forbidden:
                self.assertNotIn(token, source)

    def test_retention_contract_still_has_only_grant_expiry_cron(self):
        cron_root = ElementTree.parse(
            ADDON_ROOT / "data" / "member_checkin_cron.xml"
        ).getroot()
        cron_records = cron_root.findall("record[@model='ir.cron']")

        self.assertEqual(len(cron_records), 1)
        self.assertEqual(
            cron_records[0].find("field[@name='code']").text,
            "model._expire_allow_gym_grants()",
        )
        member_source = (ADDON_ROOT / "models" / "member_checkin.py").read_text()
        alert_source = (ADDON_ROOT / "models" / "checkin_alert.py").read_text()
        self.assertIn("Check-in records are permanent audit records.", member_source)
        self.assertIn("Check-in alerts are permanent audit records.", alert_source)
