# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Item hooks for SL Production.

The kg rule used everywhere in slprod is: kg = qty * custom_weight_gms / 1000,
where custom_weight_gms is the weight in grams of one unit of the Item's stock UOM.
For production items stocked in Nos this hook keeps a matching Kg row in the
Item's UOM conversion table (1 Kg = 1000 / weight Nos).
"""

import frappe
from frappe import _
from frappe.utils import flt

UOM_NOS = "Nos"
UOM_KG = "Kg"


def validate(doc, method=None):
	if not doc.get("custom_is_production_item"):
		return

	weight = flt(doc.get("custom_weight_gms"))
	if weight <= 0:
		frappe.msgprint(
			_("Production item {0} has no Weight (GMS). Its kg values will be 0 until it is set.").format(
				frappe.bold(doc.get("item_code") or doc.name)
			),
			title=_("Weight (GMS) missing"),
			indicator="orange",
		)
		return

	if doc.get("stock_uom") == UOM_NOS:
		set_kg_conversion(doc, weight)


def set_kg_conversion(doc, weight):
	"""Ensure one Kg row with conversion_factor = 1000 / weight; leave other UOM rows untouched."""
	factor = 1000.0 / weight
	for row in doc.get("uoms") or []:
		if row.uom == UOM_KG:
			row.conversion_factor = factor
			return
	doc.append("uoms", {"uom": UOM_KG, "conversion_factor": factor})
