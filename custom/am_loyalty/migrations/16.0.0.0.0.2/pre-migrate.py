def migrate(cr, version):
    """Convert loyalty_redemption boolean to am_line_type selection on sale.order.line."""
    cr.execute("""
        UPDATE sale_order_line
        SET am_line_type = 'loyalty_redemption'
        WHERE loyalty_redemption = TRUE
    """)
