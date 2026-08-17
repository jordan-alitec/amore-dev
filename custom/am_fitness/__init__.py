from . import models
from . import wizards

# def post_init_hook(env):
#     """Post-init hook to migrate peak/peak_periods to class_period_type"""
#     import importlib.util
#     import os
#
#     # Load the migration script from data directory
#     data_file = os.path.join(os.path.dirname(__file__), 'data', 'migrate_class_period_type.py')
#     if os.path.exists(data_file):
#         spec = importlib.util.spec_from_file_location("migrate_class_period_type", data_file)
#         module = importlib.util.module_from_spec(spec)
#         spec.loader.exec_module(module)
#         module.migrate_class_period_type(env)
