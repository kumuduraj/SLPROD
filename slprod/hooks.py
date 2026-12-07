app_name = "slprod"
app_title = "SL Production"
app_publisher = "Evonet"
app_description = "Daily production vs sales forecast dashboard"
app_email = "rajerp@evonet.lk"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# The Production tile on the /desk apps screen (and the sidebar Apps list), opening the
# Production workspace. Visible to Production User / Production Manager / System Manager.
add_to_apps_screen = [
	{
		"name": "slprod",
		"logo": "/files/gills-icon.png",
		"title": "Production",
		"route": "/desk/production",
		"has_permission": "slprod.api.app.has_app_permission",
	}
]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `slprod/dock/slprod/slprod.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# versioned filename (nginx caches /assets for a year): bump on every change
app_include_css = ["/assets/slprod/css/slprod_desk_v4.css"]

# "Change Password" for production users: Frappe's own /update-password page (asks for the old
# password, applies the password policy). v16 shows Navbar Settings rows in the sidebar header
# menu and evaluates each row's `condition`; synced into Navbar Settings by migrate.
standard_navbar_items = [
	{
		"item_label": "Change Password",
		"item_type": "Route",
		"route": "/update-password",
		"icon": "lock",
		"condition": 'frappe.user.has_role(["Production User", "Production Manager"]) '
		'&& !frappe.user.has_role("System Manager")',
		"is_standard": 1,
	},
]
# 0.1.7: hides My Settings' new-password-only button for non-System Managers
app_include_js = ["/assets/slprod/js/slprod_desk_v3.js"]

# include js, css files in header of web template
# web_include_css = "/assets/slprod/css/slprod.css"
# web_include_js = "/assets/slprod/js/slprod.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "slprod/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "slprod/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "slprod.utils.jinja_methods",
# 	"filters": "slprod.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "slprod.install.before_install"
# after_install = "slprod.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "slprod.uninstall.before_uninstall"
# after_uninstall = "slprod.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "slprod.utils.before_app_install"
# after_app_install = "slprod.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "slprod.utils.before_app_uninstall"
# after_app_uninstall = "slprod.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "slprod.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "slprod.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "slprod.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["slprod.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"slprod.tasks.all"
# 	],
# 	"daily": [
# 		"slprod.tasks.daily"
# 	],
# 	"hourly": [
# 		"slprod.tasks.hourly"
# 	],
# 	"weekly": [
# 		"slprod.tasks.weekly"
# 	],
# 	"monthly": [
# 		"slprod.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "slprod.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "slprod.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# 0.1.7: the new-password-only dialog is refused for users without level-1 write on User
override_whitelisted_methods = {
	"frappe.core.doctype.user.user.change_password": "slprod.overrides.user.change_password",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "slprod.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["slprod.utils.before_request"]
# after_request = ["slprod.utils.after_request"]

# Job Events
# ----------
# before_job = ["slprod.utils.before_job"]
# after_job = ["slprod.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"slprod.auth.validate"
# ]

# on_social_login = "slprod.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


# ---------------------------------------------------------------------------
# SL Production
# ---------------------------------------------------------------------------

doc_events = {
	"Item": {
		"validate": "slprod.overrides.item.validate",
	},
	# 0.1.8: production users get Module Profile / Default App / Default Workspace
	"User": {
		"validate": "slprod.overrides.user.apply_production_defaults",
	},
	# 0.1.9: live report / workspace / dashboard (slprod_desk_v3.js listens)
	"Daily Production Entry": {
		"on_submit": "slprod.production.notify_change",
		"on_cancel": "slprod.production.notify_change",
	},
	"Production Forecast": {
		"on_update": "slprod.production.notify_change",
		"on_trash": "slprod.production.notify_change",
	},
}

# Roles, Role Profiles and Item custom fields are shipped as fixtures.
# No Custom DocPerm on any standard DocType: Item keeps ERPNext's standard permissions.
#   Production User    = Production User only (no ERPNext role). Item access goes through
#                        slprod.api.item (item_query / get_item_details), gated on slprod doctypes.
#   Production Manager = Production Manager + Item Manager (maintains Weight/Section/Category on Item)
fixtures = [
	{"dt": "Role", "filters": [["name", "in", ["Production User", "Production Manager"]]]},
	{"dt": "Role Profile", "filters": [["name", "in", ["Production User", "Production Manager"]]]},
	{"dt": "Custom Field", "filters": [["module", "=", "SL Production"]]},
	# 0.1.6: User.enabled / module_profile / new_password at permlevel 1, so a user who may
	# write his own User record (Frappe allows that) cannot disable himself, drop his Module
	# Profile or set a password without the old one. System Manager has level 1 on User.
	{
		"dt": "Property Setter",
		"filters": [
			[
				"name",
				"in",
				["User-enabled-permlevel", "User-module_profile-permlevel", "User-new_password-permlevel"],
			]
		],
	},
]
