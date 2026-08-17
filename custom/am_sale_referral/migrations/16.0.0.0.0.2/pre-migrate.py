def migrate(cr, version):
    """Convert is_referral_gift boolean to am_line_type selection on sale.order.line."""
    cr.execute("""
        UPDATE sale_order_line
        SET am_line_type = 'referral_gift'
        WHERE is_referral_gift = TRUE
    """)
