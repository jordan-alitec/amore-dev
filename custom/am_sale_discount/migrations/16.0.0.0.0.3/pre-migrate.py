def migrate(cr, version):
    """Convert birthday_promo_claim and is_order_discount booleans to am_line_type selection."""
    cr.execute("""
        UPDATE sale_order_line
        SET am_line_type = 'birthday_promo'
        WHERE birthday_promo_claim = TRUE
    """)
    cr.execute("""
        UPDATE sale_order_line
        SET am_line_type = 'order_discount'
        WHERE is_order_discount = TRUE
    """)
