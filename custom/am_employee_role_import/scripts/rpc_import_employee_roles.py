# -*- coding: utf-8 -*-

import argparse
import base64
import getpass
import os
import sys
import xmlrpc.client


DEFAULT_FILE = "/Users/jordan/Downloads/Employee role (1).xlsx"
DEFAULT_DB = "140526-amore-live"
DEFAULT_URL = "http://localhost:8049"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Import Amore employee roles through Odoo XML-RPC.",
    )
    parser.add_argument("--url", default=os.environ.get("ODOO_URL", DEFAULT_URL))
    parser.add_argument("--db", default=os.environ.get("ODOO_DB", DEFAULT_DB))
    parser.add_argument("--username", default=os.environ.get("ODOO_USERNAME", "admin"))
    parser.add_argument("--password", default=os.environ.get("ODOO_PASSWORD"))
    parser.add_argument("--file", default=os.environ.get("EMPLOYEE_ROLE_XLSX_PATH", DEFAULT_FILE))
    parser.add_argument(
        "--no-update-existing",
        action="store_true",
        help="Skip rows whose user login already exists instead of updating those users.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    url = args.url.rstrip("/")
    password = args.password or getpass.getpass("Odoo password: ")
    update_existing = not args.no_update_existing

    if not os.path.exists(args.file):
        raise FileNotFoundError("Workbook not found: %s" % args.file)

    common = xmlrpc.client.ServerProxy("%s/xmlrpc/2/common" % url, allow_none=True)
    uid = common.authenticate(args.db, args.username, password, {})
    if not uid:
        raise RuntimeError("Odoo authentication failed for user %s on database %s" % (args.username, args.db))

    with open(args.file, "rb") as handle:
        file_base64 = base64.b64encode(handle.read()).decode("ascii")

    models = xmlrpc.client.ServerProxy("%s/xmlrpc/2/object" % url, allow_none=True)
    result = models.execute_kw(
        args.db,
        uid,
        password,
        "am.employee.role.importer",
        "import_employee_roles_file",
        [os.path.basename(args.file), file_base64, update_existing],
    )

    print("Created: %s" % result["created"])
    print("Updated: %s" % result["updated"])
    print("Skipped: %s" % result["skipped"])
    print(result["errors_csv"])


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Import failed: %s" % error, file=sys.stderr)
        sys.exit(1)
