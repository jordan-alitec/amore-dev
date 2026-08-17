# PATCH LOG

## 2026-05-11

- Added a stable `fitness_section` name to the product template Fitness settings group.
- Hid the Fitness settings group when product `division` is not `fitness`.

Files touched:
- `__manifest__.py`
- `views/product.xml`

Remaining risks:
- Product form visibility depends on the product `division` value being maintained correctly.

## 2026-05-01

- Refactored the Locker form view so `branch_locker_view_form` uses the requested layout with `name` as the title, `locker_id` in the first group, a dedicated `Member Information` section, and the existing chatter fields preserved.
