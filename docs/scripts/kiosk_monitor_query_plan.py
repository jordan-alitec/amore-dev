"""Capture literal production monitor queue SQL and local PostgreSQL plans.

Run only through ``odoo shell`` with ``TASK18_BRANCH_ID`` set to an approved
synthetic/test branch. The shell injects ``env``.
"""

import os
from unittest.mock import patch


branch_id = int(os.environ["TASK18_BRANCH_ID"])
branch = env["res.company"].browse(branch_id).exists().ensure_one()
model = env["member.checkin"]
captured = []
cursor_type = type(env.cr)
original_execute = cursor_type.execute


def capture_execute(cursor, query, params=None, log_exceptions=True):
    if "SELECT checkin.id" in query and "ORDER BY CASE WHEN" in query:
        captured.append(cursor._obj.mogrify(query, params).decode())
    return original_execute(cursor, query, params, log_exceptions)


with patch.object(
    type(model), "_get_authorized_monitor_branch", return_value=branch
), patch.object(cursor_type, "execute", capture_execute):
    model.monitor_get_queue(branch.id, filters={}, limit=100)
    model.monitor_get_queue(
        branch.id, filters={"alert_code": "O2"}, limit=100
    )

print("DATABASE=%s" % env.cr.dbname)
print("BRANCH_ID=%d" % branch.id)
print("CHECKINS=%d" % env["member.checkin"].sudo().search_count([]))
for module in env["ir.module.module"].sudo().search(
    [
        (
            "name",
            "in",
            [
                "am_operation",
                "am_fitness",
                "am_fitness_kiosk",
                "am_fitness_monitor",
            ],
        )
    ],
    order="name",
):
    print("MODULE_%s=%s" % (module.name, module.latest_version))

for label, sql in zip(
    ("UNFILTERED_EXACT_QUEUE", "ALERT_O2_EXACT_QUEUE"), captured
):
    print("\n=== %s SQL ===" % label)
    print(sql)
    print("=== %s PLAN ===" % label)
    env.cr.execute(
        "EXPLAIN (ANALYZE, BUFFERS, VERBOSE, SETTINGS) " + sql
    )
    for row in env.cr.fetchall():
        print(row[0])
