# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Shared helpers for SL Production documents.

kg rule (same as the Excel): kg = qty * weight_gms / 1000, regardless of UOM.
Item details on child rows are snapshots: they are pulled from Item on the server
only when a row is new or its item_code changed, so a later change to Item
(e.g. Weight (GMS)) never rewrites history.
"""

import calendar

import frappe
from frappe import _
from frappe.utils import flt

MONTHS = list(calendar.month_name)[1:]
SECTION_ORDER = ("Process Meat", "Crumb")
UOM_NOS = "Nos"
UOM_KG = "Kg"

ITEM_FIELDS = (
	"name",
	"item_name",
	"custom_is_production_item",
	"custom_production_section",
	"custom_production_category",
	"stock_uom",
	"custom_weight_gms",
	"disabled",
)


def kg(qty, weight_gms):
	return flt(qty) * flt(weight_gms) / 1000.0


def row_values(item):
	"""Map an Item record to the child-row snapshot fields."""
	return {
		"item_code": item.name,
		"item_name": item.item_name,
		"section": item.custom_production_section or "",
		"category": item.custom_production_category or "",
		"uom": item.stock_uom,
		"weight_gms": flt(item.custom_weight_gms),
	}


def get_item_map(item_codes):
	codes = [c for c in set(item_codes or []) if c]
	if not codes:
		return {}
	rows = frappe.get_all("Item", filters={"name": ("in", codes)}, fields=list(ITEM_FIELDS))
	return {r.name: r for r in rows}


def section_sort_key(item):
	section = item.get("custom_production_section") or ""
	rank = SECTION_ORDER.index(section) if section in SECTION_ORDER else len(SECTION_ORDER)
	return (rank, item.name)


def get_ordered_production_items(section=None):
	"""Enabled production items ordered by section (Process Meat, Crumb, blank) then item_code."""
	filters = {"custom_is_production_item": 1, "disabled": 0}
	if section:
		filters["custom_production_section"] = section
	items = frappe.get_all("Item", filters=filters, fields=list(ITEM_FIELDS))
	return sorted(items, key=section_sort_key)


def check_duplicate_items(doc, table="items"):
	rows_by_item = {}
	for row in doc.get(table):
		if row.item_code:
			rows_by_item.setdefault(row.item_code, []).append(str(row.idx))
	duplicates = [
		_("{0}: rows {1}").format(frappe.bold(code), ", ".join(idxs))
		for code, idxs in rows_by_item.items()
		if len(idxs) > 1
	]
	if duplicates:
		frappe.throw(
			_("Each item may appear only once.") + "<br>" + "<br>".join(duplicates),
			title=_("Duplicate items"),
		)


def refresh_item_details(doc, table="items"):
	"""Server is the source of truth for item details: re-pull them for new rows
	and rows whose item_code changed. Throw if an item is not a production item."""
	before = doc.get_doc_before_save()
	old_codes = {r.name: r.item_code for r in before.get(table)} if before else None

	rows = [
		r
		for r in doc.get(table)
		if r.item_code and (old_codes is None or old_codes.get(r.name) != r.item_code)
	]
	if not rows:
		return

	items = get_item_map(r.item_code for r in rows)
	for row in rows:
		item = items.get(row.item_code)
		if not item or not item.custom_is_production_item:
			frappe.throw(
				_("Row #{0}: Item {1} is not a production item.").format(row.idx, frappe.bold(row.item_code))
			)
		row.update(row_values(item))


def has_any_permission(doctype, ptypes=("create", "write")):
	return any(frappe.has_permission(doctype, ptype) for ptype in ptypes)


def check_any_permission(doctype, ptypes=("create", "write")):
	if not has_any_permission(doctype, ptypes):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


# ---- 0.1.9: live numbers ----------------------------------------------------------------------
# Frappe keeps a report page and a workspace as they were first drawn; going back to them in the
# desk shows the old numbers. slprod_desk_v2.js refreshes the Daily Production Summary, the
# Production workspace (number cards) and the Production Dashboard on this event.
REALTIME_EVENT = "slprod_production_update"


def notify_change(doc, method=None):
	"""doc_events: tell every open desk that production numbers changed (sent after commit)."""
	frappe.publish_realtime(REALTIME_EVENT, {"doctype": doc.doctype, "name": doc.name}, after_commit=True)
