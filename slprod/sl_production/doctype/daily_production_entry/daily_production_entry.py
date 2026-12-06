# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate

from slprod.production import (
	MONTHS,
	UOM_KG,
	UOM_NOS,
	check_any_permission,
	check_duplicate_items,
	get_ordered_production_items,
	kg,
	refresh_item_details,
	row_values,
)

DOCTYPE = "Daily Production Entry"


class DailyProductionEntry(Document):
	def validate(self):
		self.validate_posting_date()
		self.remove_empty_rows()
		check_duplicate_items(self)
		refresh_item_details(self)
		self.validate_weights()
		self.calculate()

	def before_submit(self):
		if not self.items:
			frappe.throw(_("Enter a quantity for at least one item before submitting."))

	def validate_posting_date(self):
		if getdate(self.posting_date) > getdate(nowdate()):
			frappe.throw(_("Posting Date cannot be in the future."))

	def remove_empty_rows(self):
		rows = [row for row in self.items if flt(row.qty) > 0]
		if len(rows) != len(self.items):
			self.set("items", rows)
			for idx, row in enumerate(self.items, 1):
				row.idx = idx

	def validate_weights(self):
		missing = sorted({row.item_code for row in self.items if flt(row.weight_gms) <= 0})
		if missing:
			frappe.throw(
				"<br>".join(
					_("Set Weight (GMS) on Item {0} first").format(frappe.bold(code)) for code in missing
				),
				title=_("Weight (GMS) missing"),
			)

	def calculate(self):
		total_nos = total_kg_uom = total_kg = 0.0
		for row in self.items:
			row.qty_kg = kg(row.qty, row.weight_gms)
			if row.uom == UOM_NOS:
				total_nos += flt(row.qty)
			elif row.uom == UOM_KG:
				total_kg_uom += flt(row.qty)
			total_kg += row.qty_kg
		self.total_qty_nos = total_nos
		self.total_qty_kg_uom = total_kg_uom
		self.total_kg = total_kg


@frappe.whitelist()
def get_items(posting_date=None, section=None):
	"""Production items (optionally one section) as blank rows, in the order of that
	month's Production Forecast when one exists; items not in the forecast follow."""
	check_any_permission(DOCTYPE)
	items = get_ordered_production_items(section or None)

	forecast_order = {}
	date = getdate(posting_date or nowdate())
	forecast = frappe.db.get_value(
		"Production Forecast", {"year": date.year, "month": MONTHS[date.month - 1]}, "name"
	)
	if forecast:
		codes = frappe.get_all(
			"Production Forecast Item",
			filters={"parent": forecast, "parenttype": "Production Forecast"},
			pluck="item_code",
			order_by="idx",
		)
		forecast_order = {code: i for i, code in enumerate(codes)}

	position = {item.name: i for i, item in enumerate(items)}
	items.sort(
		key=lambda it: (0, forecast_order[it.name]) if it.name in forecast_order else (1, position[it.name])
	)
	return {"forecast": forecast, "rows": [row_values(item) for item in items]}
