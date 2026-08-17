# -*- coding: utf-8 -*-

import argparse
import getpass
import os
import sys
import xmlrpc.client


DEFAULT_DB = "140526-amore-live"
DEFAULT_URL = "http://localhost:8049"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Ensure imported Amore user roles have the current JSON-mapped groups.",
    )
    parser.add_argument("--url", default=os.environ.get("ODOO_URL", DEFAULT_URL))
    parser.add_argument("--db", default=os.environ.get("ODOO_DB", DEFAULT_DB))
    parser.add_argument("--username", default=os.environ.get("ODOO_USERNAME", "admin"))
    parser.add_argument("--password", default=os.environ.get("ODOO_PASSWORD"))
    parser.add_argument(
        "--replace-groups",
        action="store_true",
        help="Replace each imported user's groups with the exact JSON role mapping.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    url = args.url.rstrip("/")
    password = args.password or getpass.getpass("Odoo password: ")

    common = xmlrpc.client.ServerProxy("%s/xmlrpc/2/common" % url, allow_none=True)
    uid = common.authenticate(args.db, args.username, password, {})
    if not uid:
        raise RuntimeError("Odoo authentication failed for user %s on database %s" % (args.username, args.db))

    models = xmlrpc.client.ServerProxy("%s/xmlrpc/2/object" % url, allow_none=True)
    result = models.execute_kw(
        args.db,
        uid,
        password,
        "am.employee.role.importer",
        "ensure_imported_role_permissions",
        [args.replace_groups],
    )

    print("Checked: %s" % result["checked"])
    print("Updated: %s" % result["updated"])
    print("Skipped: %s" % result["skipped"])
    print(result["errors_csv"])


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Ensure failed: %s" % error, file=sys.stderr)
        sys.exit(1)
