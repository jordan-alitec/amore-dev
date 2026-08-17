import ast
import unittest
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]


def load_manifest(module_name):
    manifest_path = ROOT / "custom" / module_name / "__manifest__.py"
    return ast.literal_eval(manifest_path.read_text())


class FreshInstallPrerequisiteTests(unittest.TestCase):
    def test_am_master_loads_category_and_roles_before_access_groups(self):
        manifest = load_manifest("am_master")
        roles_path = "security/amore_roles.xml"
        access_path = "security/amore_access.xml"

        self.assertLess(manifest["data"].index(roles_path), manifest["data"].index(access_path))

        roles_root = ElementTree.parse(ROOT / "custom" / "am_master" / roles_path).getroot()
        records = roles_root.findall("record")
        category_index = next(
            index
            for index, record in enumerate(records)
            if record.get("id") == "module_category_amore"
        )
        first_category_reference = next(
            index
            for index, record in enumerate(records)
            if record.find("field[@name='category_id'][@ref='am_master.module_category_amore']")
            is not None
        )

        self.assertLess(category_index, first_category_reference)

    def test_am_sale_ui_directly_depends_on_commission_fields_provider(self):
        manifest = load_manifest("am_sale_ui")

        self.assertIn("am_sale_commission", manifest["depends"])

    def test_am_sale_ui_directly_depends_on_xml_id_provider(self):
        manifest = load_manifest("am_sale_ui")
        menus_root = ElementTree.parse(
            ROOT / "custom" / "am_sale_ui" / "views" / "menus.xml"
        ).getroot()
        referenced_modules = {
            value.split(".", 1)[0]
            for element in menus_root.iter()
            for value in element.attrib.values()
            if "." in value
        }

        self.assertIn("website", referenced_modules)
        self.assertIn("website", manifest["depends"])

    def test_fitness_kiosk_directly_depends_on_trainer_model_provider(self):
        manifest = load_manifest("am_fitness_kiosk")
        partner_model = (
            ROOT / "custom" / "am_fitness_kiosk" / "models" / "res_partner.py"
        ).read_text()

        self.assertIn('self.env["trainer.booking"]', partner_model)
        self.assertIn("am_personal_trainer", manifest["depends"])


if __name__ == "__main__":
    unittest.main()
