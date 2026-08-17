def migrate(cr, version):
    """Add sequence column to referral_rule with default value 1."""
    cr.execute("""
        ALTER TABLE referral_rule
        ADD COLUMN IF NOT EXISTS sequence INTEGER NOT NULL DEFAULT 1
    """)
