def migrate(cr, version):
    """Allow NOT NULL on fitness_instructor_attendance.employee_id (orphan rows)."""
    cr.execute(
        """
        DELETE FROM fitness_instructor_attendance
        WHERE employee_id IS NULL;
        """
    )
