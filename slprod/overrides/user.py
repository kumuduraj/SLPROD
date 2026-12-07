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
