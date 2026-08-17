from . import models
from . import wizards


def uninstall_hook(cr, registry):
    """
    Hook to reset the Contacts menu parent when uninstalling am_master module.
    This removes the parent relationship set on contacts.menu_contacts.
    """
    from odoo import api, SUPERUSER_ID

    env = api.Environment(cr, SUPERUSER_ID, {})

    # Reset the parent of Contacts menu to default (False/None)
    contacts_menu = env.ref('contacts.menu_contacts', raise_if_not_found=False)
    if contacts_menu:
        contacts_menu.write({'parent_id': False})
