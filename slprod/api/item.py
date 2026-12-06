# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Item access for SL Production users.

Production users hold no ERPNext role, so they cannot read Item. These methods give
them exactly what the production forms need: a search over production items and
the snapshot fields of one item. Access is gated on the slprod doctypes.
"""

import frappe
from frappe import _
from frappe.utils import cint

from slprod.production import get_item_map

GATE = (
	("Daily Production Entry", "create"),
	("Daily Production Entry", "read"),
	("Production Forecast", "create"),
	("Production Forecast", "read"),
)
DEFAULT_PAGE_LEN = 20
MAX_PAGE_LEN = 50


def check_production_access():
	if not any(frappe.has_permission(doctype, ptype) for doctype, ptype in GATE):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def item_query(doctype, txt, searchfield, start, page_len, filters):
	check_production_access()

	page_len = min(cint(page_len) or DEFAULT_PAGE_LEN, MAX_PAGE_LEN)
	txt = (txt or "").strip()
	values = {
		"txt": f"%{txt}%",
		"exact": txt,
		"start": max(cint(start), 0),
		"page_len": page_len,
	}

	section_condition = ""
	section = filters.get("section") if isinstance(filters, dict) else None
	if section:
		section_condition = "and custom_production_section = %(section)s"
		values["section"] = section

	return frappe.db.sql(
		f"""
		select name, item_name, custom_production_section, stock_uom
		from `tabItem`
		where custom_is_production_item = 1
			and disabled = 0
			and (name like %(txt)s or item_name like %(txt)s)
			{section_condition}
		order by (name = %(exact)s) desc, name
		limit %(page_len)s offset %(start)s
		""",
		values,
	)


@frappe.whitelist()
def get_item_details(item_code):
	check_production_access()
	item = get_item_map([item_code]).get(item_code)
	if not item or not item.custom_is_production_item:
		frappe.throw(_("Item {0} is not a production item.").format(frappe.bold(item_code)))
	return {
		"item_code": item.name,
		"item_name": item.item_name,
		"custom_production_section": item.custom_production_section,
		"custom_production_category": item.custom_production_category,
		"stock_uom": item.stock_uom,
		"custom_weight_gms": item.custom_weight_gms,
	}
