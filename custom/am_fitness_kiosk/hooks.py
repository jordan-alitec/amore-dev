import logging
import uuid
from datetime import timezone

import pytz
from psycopg2.extras import execute_values

from odoo import SUPERUSER_ID, api, fields


_logger = logging.getLogger(__name__)
_DEFAULT_BATCH_SIZE = 500
_CHECKIN_COUNTERS = ("checkins_success", "checkins_unknown")
_PACKAGE_COUNTERS = ("packages_used", "packages_unknown")


def _empty_counts():
    return {key: 0 for key in _CHECKIN_COUNTERS + _PACKAGE_COUNTERS}


def _business_date(value, tz_name):
    if not value:
        return None
    try:
        branch_tz = pytz.timezone(tz_name or "UTC")
    except pytz.UnknownTimeZoneError:
        branch_tz = pytz.UTC
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(branch_tz).date()


def _package_effect_type(row):
    effect_types = [
        effect_type
        for effect_type, column in (
            ("pt", "package_pt"),
            ("wellness", "package_wellness"),
            ("class", "package_class"),
            ("gym", "package_gym"),
        )
        if row.get(column)
    ]
    return effect_types[0] if len(effect_types) == 1 else None


def _checkin_type(row):
    if row["gym_effect_at"]:
        return "gym"
    if row["class_effect_at"]:
        return "class"
    if row["pt_effect_at"]:
        return "pt"
    if row["wellness_effect"]:
        return "wellness"
    package_type = _package_effect_type(row)
    if package_type:
        return package_type
    return row["checkin_type"] if row["checkin_type"] in {
        "class",
        "gym",
        "pt",
        "wellness",
    } else None


def _checkin_completed_at(row):
    return (
        row["gym_effect_at"]
        or row["class_effect_at"]
        or row["pt_effect_at"]
        or (row["checkin_time"] if row["wellness_effect"] else None)
        or row["package_effect_at"]
    )


def _checkin_evidence_query(has_wellness):
    pt_origin = """
        pu.pt_booking_id IS NOT NULL
        AND EXISTS (
            SELECT 1 FROM trainer_booking booking
             WHERE booking.id = pu.pt_booking_id
               AND booking.partner_id = mc.partner_id
               AND booking.company_id = mc.company_id
        )
    """
    wellness_origin = """
        EXISTS (
            SELECT 1
              FROM therapy_order therapy
             WHERE therapy.id = pu.therapy_order_id
               AND therapy.partner_id = mc.partner_id
               AND therapy.company_id = mc.company_id
        )
    """ if has_wellness else "FALSE"
    class_origin = """
        EXISTS (
            SELECT 1 FROM class_booking booking
             WHERE booking.package_usage_id = pu.id
               AND booking.partner_id = mc.partner_id
               AND booking.company_id = mc.company_id
               AND booking.state IN ('show_up', 'attended')
               AND booking.member_check_in_time IS NOT NULL
        )
    """
    gym_origin = """
        EXISTS (
            SELECT 1 FROM gym_usage usage
             WHERE usage.package_usage_id = pu.id
               AND usage.partner_id = mc.partner_id
               AND usage.company_id = mc.company_id
               AND usage.state = 'used'
        )
    """
    return f"""
        SELECT mc.id,
               mc.checkin_time,
               mc.checkin_type,
               COALESCE(company_partner.tz, 'UTC') AS branch_tz,
               CASE
                   WHEN gym.id IS NOT NULL
                   THEN COALESCE(gym.entry_time, mc.checkin_time)
                   ELSE NULL
               END AS gym_effect_at,
               class_effect.effect_at AS class_effect_at,
               pt_effect.effect_at AS pt_effect_at,
               wellness.effect_exists AS wellness_effect,
               package_effect.effect_at AS package_effect_at,
               package_effect.package_pt,
               package_effect.package_wellness,
               package_effect.package_class,
               package_effect.package_gym,
               mc.checkin_uuid,
               mc.first_scan_at,
               mc.business_date,
               mc.version,
               mc.sync_sequence
          FROM member_checkin mc
     LEFT JOIN res_company company ON company.id = mc.company_id
     LEFT JOIN res_partner company_partner ON company_partner.id = company.partner_id
     LEFT JOIN gym_entry_log gym
            ON gym.id = mc.gym_entry_log_id
           AND gym.partner_id = mc.partner_id
           AND gym.branch_id = mc.company_id
     LEFT JOIN LATERAL (
            SELECT MIN(booking.member_check_in_time) AS effect_at
              FROM class_booking booking
             WHERE booking.partner_id = mc.partner_id
               AND booking.company_id = mc.company_id
               AND booking.state IN ('show_up', 'attended')
               AND booking.member_check_in_time IS NOT NULL
               AND (
                    booking.id = mc.class_booking_id
                    OR EXISTS (
                        SELECT 1
                          FROM member_checkin_class_booking_rel relation
                         WHERE relation.checkin_id = mc.id
                           AND relation.class_booking_id = booking.id
                    )
               )
        ) class_effect ON TRUE
     LEFT JOIN LATERAL (
            SELECT MIN(booking.member_checkin_time) AS effect_at
              FROM trainer_booking booking
              JOIN member_checkin_trainer_booking_rel relation
                ON relation.trainer_booking_id = booking.id
               AND relation.checkin_id = mc.id
             WHERE booking.partner_id = mc.partner_id
               AND booking.company_id = mc.company_id
               AND booking.state IN ('checked_in', 'complete')
               AND booking.member_checkin_time IS NOT NULL
        ) pt_effect ON TRUE
     LEFT JOIN LATERAL (
            SELECT TRUE AS effect_exists
              FROM service_booking booking
             WHERE booking.id = mc.service_booking_id
               AND booking.partner_id = mc.partner_id
               AND booking.company_id = mc.company_id
               AND booking.state IN ('checked_in', 'checked_out')
             LIMIT 1
        ) wellness ON TRUE
     LEFT JOIN LATERAL (
            SELECT MIN(pu.start_datetime) AS effect_at,
                   BOOL_OR({pt_origin}) AS package_pt,
                   BOOL_OR({wellness_origin}) AS package_wellness,
                   BOOL_OR({class_origin}) AS package_class,
                   BOOL_OR({gym_origin}) AS package_gym
              FROM member_checkin_package_usage_rel relation
              JOIN package_usage pu ON pu.id = relation.package_usage_id
              JOIN service_package package ON package.id = pu.service_package_id
             WHERE relation.checkin_id = mc.id
               AND pu.partner_id = mc.partner_id
               AND package.partner_id = mc.partner_id
               AND pu.package_type = 'service'
               AND pu.state = 'used'
               AND pu.qty > 0
               AND pu.start_datetime IS NOT NULL
               AND (
                   ({pt_origin})
                   OR ({wellness_origin})
                   OR ({class_origin})
                   OR ({gym_origin})
               )
        ) package_effect ON TRUE
         WHERE mc.result_code IS NULL
           AND mc.id > %s
      ORDER BY mc.id
         LIMIT %s
    """


def _backfill_checkins(env, counts, batch_size):
    cursor = env.cr
    last_id = 0
    has_wellness = "therapy_order_id" in env["package.usage"]._fields
    query = _checkin_evidence_query(has_wellness)
    while True:
        cursor.execute(query, [last_id, batch_size])
        rows = cursor.dictfetchall()
        if not rows:
            break
        last_id = rows[-1]["id"]
        values = []
        for row in rows:
            completed_at = _checkin_completed_at(row)
            success = bool(completed_at)
            sequence = row["sync_sequence"]
            if sequence is None:
                sequence = env["member.checkin"]._next_sync_sequence()
            values.append(
                (
                    row["id"],
                    "success" if success else "legacy",
                    "LEGACY_SUCCESS" if success else "LEGACY_UNKNOWN",
                    _checkin_type(row),
                    row["checkin_uuid"] or str(uuid.uuid4()),
                    row["first_scan_at"] or row["checkin_time"],
                    completed_at,
                    row["business_date"]
                    or _business_date(row["checkin_time"], row["branch_tz"]),
                    row["version"] or 1,
                    sequence,
                )
            )
        execute_values(
            cursor._obj,
            """
            UPDATE member_checkin target
               SET state = source.state,
                   result_code = source.result_code,
                   checkin_type = source.checkin_type,
                   checkin_uuid = source.checkin_uuid,
                   first_scan_at = source.first_scan_at::timestamp,
                   completed_at = source.completed_at::timestamp,
                   business_date = source.business_date::date,
                   allow_gym_state = 'none',
                   origin_block_code = NULL,
                   version = source.version::integer,
                   sync_sequence = source.sync_sequence::integer
              FROM (VALUES %s) AS source(
                    id, state, result_code, checkin_type, checkin_uuid,
                    first_scan_at, completed_at, business_date, version,
                    sync_sequence
              )
             WHERE target.id = source.id
               AND target.result_code IS NULL
         RETURNING target.result_code
            """,
            values,
            page_size=batch_size,
        )
        for (result_code,) in cursor.fetchall():
            key = (
                "checkins_success"
                if result_code == "LEGACY_SUCCESS"
                else "checkins_unknown"
            )
            counts[key] += 1
    env["member.checkin"].invalidate_model(
        [
            "state",
            "result_code",
            "checkin_type",
            "checkin_uuid",
            "first_scan_at",
            "completed_at",
            "business_date",
            "allow_gym_state",
            "origin_block_code",
            "version",
            "sync_sequence",
        ]
    )


def _package_evidence_query(has_wellness):
    wellness_origin = """
        EXISTS (
            SELECT 1
              FROM therapy_order therapy
             WHERE therapy.id = usage.therapy_order_id
               AND therapy.partner_id = package.partner_id
        )
    """ if has_wellness else "FALSE"
    wellness_provenance = """
        AND (
            usage.therapy_order_id IS NULL
            OR EXISTS (
                SELECT 1
                  FROM therapy_order therapy
                 WHERE therapy.id = usage.therapy_order_id
                   AND therapy.partner_id = package.partner_id
                   AND therapy.company_id = checkin.company_id
            )
        )
    """ if has_wellness else ""
    return f"""
        SELECT package.id,
               evidence.start_datetime,
               evidence.member_checkin_id,
               evidence.origin_pt,
               evidence.origin_wellness,
               evidence.origin_class,
               evidence.origin_gym
          FROM service_package package
     LEFT JOIN LATERAL (
            SELECT candidate.start_datetime,
                   candidate.member_checkin_id,
                   candidate.origin_pt,
                   candidate.origin_wellness,
                   candidate.origin_class,
                   candidate.origin_gym
              FROM (
                    SELECT usage.start_datetime,
                           CASE
                               WHEN checkin.partner_id = package.partner_id
                                AND (
                                    usage.pt_booking_id IS NULL
                                    OR EXISTS (
                                        SELECT 1
                                          FROM trainer_booking booking
                                         WHERE booking.id = usage.pt_booking_id
                                           AND booking.partner_id = package.partner_id
                                           AND booking.company_id = checkin.company_id
                                    )
                                )
                                {wellness_provenance}
                                AND NOT EXISTS (
                                    SELECT 1
                                      FROM class_booking booking
                                     WHERE booking.package_usage_id = usage.id
                                       AND booking.partner_id = package.partner_id
                                       AND booking.company_id IS DISTINCT FROM checkin.company_id
                                )
                                AND NOT EXISTS (
                                    SELECT 1
                                      FROM gym_usage gym
                                     WHERE gym.package_usage_id = usage.id
                                       AND gym.partner_id = package.partner_id
                                       AND gym.company_id IS DISTINCT FROM checkin.company_id
                                )
                               THEN checkin.id
                               ELSE NULL
                           END AS member_checkin_id,
                           (
                               usage.pt_booking_id IS NOT NULL
                               AND EXISTS (
                                   SELECT 1 FROM trainer_booking booking
                                    WHERE booking.id = usage.pt_booking_id
                                      AND booking.partner_id = package.partner_id
                               )
                           ) AS origin_pt,
                           ({wellness_origin}) AS origin_wellness,
                           EXISTS (
                               SELECT 1 FROM class_booking booking
                                WHERE booking.package_usage_id = usage.id
                                  AND booking.partner_id = package.partner_id
                                  AND booking.state IN ('show_up', 'attended')
                                  AND booking.member_check_in_time IS NOT NULL
                           ) AS origin_class,
                           EXISTS (
                               SELECT 1 FROM gym_usage gym
                                WHERE gym.package_usage_id = usage.id
                                  AND gym.partner_id = package.partner_id
                                  AND gym.state = 'used'
                           ) AS origin_gym,
                           1 AS source_rank,
                           usage.id AS source_id
                      FROM package_usage usage
                 LEFT JOIN member_checkin checkin
                        ON checkin.id = usage.member_checkin_id
                     WHERE usage.service_package_id = package.id
                       AND usage.partner_id = package.partner_id
                       AND usage.package_type = 'service'
                       AND usage.state = 'used'
                       AND usage.qty > 0
                       AND usage.start_datetime IS NOT NULL

                     UNION ALL

                    SELECT booking.member_check_in_time AS start_datetime,
                           (
                               SELECT CASE
                                          WHEN COUNT(DISTINCT checkin.id) = 1
                                          THEN MIN(checkin.id)
                                          ELSE NULL
                                      END
                                 FROM member_checkin checkin
                            LEFT JOIN member_checkin_class_booking_rel relation
                                   ON relation.checkin_id = checkin.id
                                  AND relation.class_booking_id = booking.id
                                WHERE checkin.partner_id = package.partner_id
                                  AND checkin.company_id = booking.company_id
                                  AND checkin.state = 'success'
                                  AND checkin.checkin_type = 'class'
                                  AND checkin.result_code IN (
                                      'CLASS_CHECKIN_SUCCESS',
                                      'LEGACY_SUCCESS'
                                  )
                                  AND date_trunc(
                                      'second', checkin.checkin_time
                                  ) = date_trunc(
                                      'second', booking.member_check_in_time
                                  )
                                  AND date_trunc(
                                      'second',
                                      COALESCE(
                                          checkin.first_scan_at,
                                          checkin.checkin_time
                                      )
                                  ) = date_trunc(
                                      'second', booking.member_check_in_time
                                  )
                                  AND (
                                      checkin.class_booking_id = booking.id
                                      OR relation.class_booking_id IS NOT NULL
                                  )
                           ) AS member_checkin_id,
                           FALSE AS origin_pt,
                           FALSE AS origin_wellness,
                           TRUE AS origin_class,
                           FALSE AS origin_gym,
                           0 AS source_rank,
                           booking.id AS source_id
                      FROM class_booking booking
                     WHERE booking.service_package_id = package.id
                       AND booking.partner_id = package.partner_id
                       AND booking.state IN ('show_up', 'attended')
                       AND booking.member_check_in_time IS NOT NULL
              ) candidate
          ORDER BY candidate.start_datetime,
                   candidate.source_rank,
                   candidate.source_id
             LIMIT 1
        ) evidence ON TRUE
         WHERE package.first_usage_state IS NULL
           AND package.id > %s
      ORDER BY package.id
         LIMIT %s
    """


def _package_usage_type(row):
    origins = [
        usage_type
        for usage_type, column in (
            ("pt", "origin_pt"),
            ("wellness", "origin_wellness"),
            ("class", "origin_class"),
            ("gym", "origin_gym"),
        )
        if row.get(column)
    ]
    return origins[0] if len(origins) == 1 else "other"


def _backfill_packages(env, counts, batch_size):
    cursor = env.cr
    last_id = 0
    query = _package_evidence_query(
        "therapy_order_id" in env["package.usage"]._fields
    )
    while True:
        cursor.execute(query, [last_id, batch_size])
        rows = cursor.dictfetchall()
        if not rows:
            break
        last_id = rows[-1]["id"]
        values = []
        for row in rows:
            is_used = bool(row["start_datetime"])
            values.append(
                (
                    row["id"],
                    "used" if is_used else "unknown",
                    row["start_datetime"],
                    _package_usage_type(row) if is_used else None,
                    row["member_checkin_id"] if is_used else None,
                )
            )
        execute_values(
            cursor._obj,
            """
            UPDATE service_package target
               SET first_usage_state = source.first_usage_state,
                   first_used_at = source.first_used_at::timestamp,
                   first_usage_type = source.first_usage_type,
                   first_usage_checkin_id = source.first_usage_checkin_id::integer
              FROM (VALUES %s) AS source(
                    id, first_usage_state, first_used_at, first_usage_type,
                    first_usage_checkin_id
              )
             WHERE target.id = source.id
               AND target.first_usage_state IS NULL
         RETURNING target.first_usage_state
            """,
            values,
            page_size=batch_size,
        )
        for (state,) in cursor.fetchall():
            counts["packages_used" if state == "used" else "packages_unknown"] += 1
    env["service.package"].invalidate_model(
        [
            "first_usage_state",
            "first_used_at",
            "first_usage_type",
            "first_usage_checkin_id",
        ]
    )


def backfill_historical_kiosk_data(env, batch_size=_DEFAULT_BATCH_SIZE):
    """Classify pre-monitor records without invoking business-effect hooks."""
    batch_size = int(batch_size)
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    counts = _empty_counts()
    _backfill_checkins(env, counts, batch_size)
    _backfill_packages(env, counts, batch_size)
    _logger.info(
        "Historical kiosk backfill: success=%d unknown=%d packages_used=%d "
        "packages_unknown=%d",
        counts["checkins_success"],
        counts["checkins_unknown"],
        counts["packages_used"],
        counts["packages_unknown"],
    )
    return counts


def post_init_hook(cr, registry):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env = env(context={
        "allowed_company_ids": env["res.company"].sudo().search([]).ids,
    })
    backfill_historical_kiosk_data(env)
