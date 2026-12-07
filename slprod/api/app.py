# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""The Production tile on the /desk apps screen (``add_to_apps_screen`` in hooks.py)."""

import frappe

APP_ROLES = frozenset(("Production User", "Production Manager", "System Manager"))


def has_app_permission():
	"""Show the Production tile to production users, production managers and system managers."""
	if frappe.session.user == "Administrator":
		return True
	return bool(APP_ROLES.intersection(frappe.get_roles()))
