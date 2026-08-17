from odoo import api, SUPERUSER_ID, Command

from . import models
from . import wizards
from . import reports


def post_init_hook(cr, registry):
    """Merge legacy am_wellness.group_therapist into am_master.group_wellness_therapist."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    master = env.ref("am_master.group_wellness_therapist", raise_if_not_found=False)
    if not master:
        return
    data = env["ir.model.data"].sudo().search(
        [
            ("module", "=", "am_wellness"),
            ("name", "=", "group_therapist"),
            ("model", "=", "res.groups"),
        ],
        limit=1,
    )
    if not data:
        return
    old = env["res.groups"].browse(data.res_id)
    if not old.exists() or old.id == master.id:
        data.unlink()
        return
    for user in old.users:
        user.sudo().write(
            {"groups_id": [Command.unlink(old.id), Command.link(master.id)]}
        )
    old.sudo().unlink()
    data.unlink()
