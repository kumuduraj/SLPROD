"""User password changes (0.1.7).

My Settings > Profile > Change Password (and the phone Profile page and the User form) open
`frappe.ui.show_change_password_dialog` (frappe/public/js/frappe/utils/user.js), which calls
`frappe.core.doctype.user.user.change_password` with only a new password. Since 0.1.6
`new_password` is at permlevel 1, so for a user without level-1 write the save silently drops
the password while the dialog still shows "Password changed".

This override (hooks.override_whitelisted_methods) refuses that call for such users with a
clear message; users with level-1 write on User (System Manager) get Frappe's function unchanged.
"""

import frappe
from frappe import _
from frappe.core.doctype.user.user import change_password as frappe_change_password

PASSWORD_PERMLEVEL = 1


def has_password_permlevel_write() -> bool:
	"""True if one of the session user's roles has write on User at the password permlevel."""
	roles = set(frappe.get_roles())
	return any(
		p.permlevel == PASSWORD_PERMLEVEL and p.write and p.role in roles
		for p in frappe.get_meta("User").permissions
	)


@frappe.whitelist()
def change_password(user: str, new_password: str, logout_all_sessions: int = 1) -> None:
	if not has_password_permlevel_write():
		frappe.throw(_("Use Change Password (/update-password) — your current password is required."))
	return frappe_change_password(
		user=user, new_password=new_password, logout_all_sessions=logout_all_sessions
	)


# ---- 0.1.8: defaults for production users ---------------------------------------------------

PRODUCTION_ROLE_PROFILES = ("Production User", "Production Manager")
PRODUCTION_MODULE_PROFILE = "SL Production"
PRODUCTION_DEFAULT_APP = "slprod"
PRODUCTION_DEFAULT_WORKSPACE = "Production"


def apply_production_defaults(doc, method=None):
	"""User validate (doc_events): users whose Role Profile is Production User / Manager get
	Module Profile = SL Production (enforced), Default App = slprod and Default Workspace =
	Production (only when empty). Users with System Manager are never touched.

	Runs after User.validate, so role profiles have already been turned into roles; the module
	profile's blocked modules are re-applied with Frappe's own validate_allowed_modules().
	"""
	profiles = {r.role_profile for r in doc.get("role_profiles") or []}
	if doc.get("role_profile_name"):
		profiles.add(doc.role_profile_name)
	if not profiles & set(PRODUCTION_ROLE_PROFILES):
		return
	if "System Manager" in {r.role for r in doc.get("roles") or []}:
		return
	if doc.module_profile != PRODUCTION_MODULE_PROFILE:
		if frappe.db.exists("Module Profile", PRODUCTION_MODULE_PROFILE):
			doc.module_profile = PRODUCTION_MODULE_PROFILE
			doc.validate_allowed_modules()
		else:
			frappe.msgprint(
				_("Module Profile {0} does not exist; create it (see the slprod README).").format(
					PRODUCTION_MODULE_PROFILE
				),
				indicator="orange",
				alert=True,
			)
	if not doc.get("default_app"):
		doc.default_app = PRODUCTION_DEFAULT_APP
	if not doc.get("default_workspace") and frappe.db.exists("Workspace", PRODUCTION_DEFAULT_WORKSPACE):
		doc.default_workspace = PRODUCTION_DEFAULT_WORKSPACE

