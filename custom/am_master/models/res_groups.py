# -*- coding: utf-8 -*-
"""Show boolean-style application groups on res.users without debug mode.

Odoo 16 wraps those groups in ``<group groups="base.group_no_one" attrs="..."/>``
(see ``res.groups.GroupsView._update_user_groups_view``). The User Type block
uses ``groups="base.group_no_one"`` without ``attrs``; the boolean block uses
both — we only strip the latter.
"""
from lxml import etree

from odoo import Command, api, models


class ResGroups(models.Model):
    _inherit = "res.groups"

    @api.model
    def _merge_legacy_wellness_therapist_if_needed(self):
        """One-time: users on am_wellness.group_therapist -> am_master.group_wellness_therapist."""
        icp = self.env["ir.config_parameter"].sudo()
        if icp.get_param("am_master.legacy_wellness_therapist_merged") == "1":
            return
        master = self.env.ref(
            "am_master.group_wellness_therapist", raise_if_not_found=False
        )
        if not master:
            return
        data = self.env["ir.model.data"].sudo().search(
            [
                ("module", "=", "am_wellness"),
                ("name", "=", "group_therapist"),
                ("model", "=", "res.groups"),
            ],
            limit=1,
        )
        if not data:
            icp.set_param("am_master.legacy_wellness_therapist_merged", "1")
            return
        old = self.env["res.groups"].browse(data.res_id)
        if not old.exists() or old.id == master.id:
            data.unlink()
            icp.set_param("am_master.legacy_wellness_therapist_merged", "1")
            return
        for user in old.users:
            user.sudo().write(
                {"groups_id": [Command.unlink(old.id), Command.link(master.id)]}
            )
        old.sudo().unlink()
        data.unlink()
        icp.set_param("am_master.legacy_wellness_therapist_merged", "1")

    @api.model
    def _update_user_groups_view(self):
        self._merge_legacy_wellness_therapist_if_needed()
        super()._update_user_groups_view()
        view = self.env.ref("base.user_groups_view", raise_if_not_found=False)
        if not view or not view.arch or "GENERATED AUTOMATICALLY BY GROUPS" not in view.arch:
            return
        try:
            root = etree.fromstring(view.arch.encode("utf-8"))
        except etree.XMLSyntaxError:
            return
        changed = False
        for node in root.xpath("//group[@groups='base.group_no_one'][@attrs]"):
            node.attrib.pop("groups", None)
            changed = True
        if not changed:
            return
        new_arch = etree.tostring(root, encoding="unicode")
        if new_arch != view.arch:
            view.with_context(lang=None).write({"arch": new_arch})
