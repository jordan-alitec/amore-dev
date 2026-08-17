from . import models
from . import wizards


def post_init_hook(cr, registry):
    """Regenerate user groups view (Amore boolean groups visible without debug)."""
    from odoo import api, SUPERUSER_ID

    env = api.Environment(cr, SUPERUSER_ID, {})
    env["res.groups"]._update_user_groups_view()


def uninstall_hook(cr, registry):
    """
    Hook to reset the Contacts menu parent when uninstalling am_master module.
    This removes the parent relationship set on contacts.menu_contacts.
    """
    from odoo import api, SUPERUSER_ID

    env = api.Environment(cr, SUPERUSER_ID, {})

    # Reset the parent of Employee menu to default (False/None)
    hr_menu = env.ref('hr.menu_hr_root', raise_if_not_found=False)
    if hr_menu:
        hr_menu.write({'parent_id': False})
