from odoo import SUPERUSER_ID, api


def _column_exists(cr, table_name, column_name):
    cr.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
        """,
        (table_name, column_name),
    )
    return bool(cr.fetchone())


def migrate(cr, version):
    if not _column_exists(cr, "sale_order_line", "therapist_commission"):
        return
    if not _column_exists(cr, "sale_order_line", "am_line_type"):
        return

    cr.execute(
        """
        UPDATE sale_order_line
        SET am_line_type = 'therapist_commission'
        WHERE therapist_commission = TRUE
        """
    )