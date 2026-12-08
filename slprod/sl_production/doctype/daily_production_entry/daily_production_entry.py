# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, format_date, fmt_money, getdate, nowdate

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
		self.check_already_entered()
		refresh_item_details(self)
		self.validate_weights()
		self.calculate()

	def before_submit(self):
		if not self.items:
			frappe.throw(_("Enter a quantity for at least one item before submitting."))

	def check_already_entered(self):
		"""0.1.11: an item already in a submitted entry for the same Posting Date needs the
		"Confirm additional production" tick (genuine second batch); without it the save is refused.
		Section does not matter (it only limits Get Items)."""
		others = other_submitted_entries(self.posting_date, [row.item_code for row in self.items], self.name)
		if not others:
			return
		names = {row.item_code: row.item_name for row in self.items}
		message = already_entered_html(self.posting_date, others, names)
		if self.confirm_additional_production:
			frappe.msgprint(message, title=_("Additional production confirmed"), indicator="orange")
		else:
			frappe.throw(
				message
				+ "<br><br>"
				+ _("If this is a genuine additional batch, tick {0} and save again.").format(
					frappe.bold(_("Confirm additional production"))
				),
				title=_("Already entered for this date"),
			)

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


def other_submitted_entries(posting_date, item_codes, exclude=None):
	"""{item_code: [{entry, qty, uom}]} from submitted entries dated posting_date (not `exclude`)."""
	item_codes = sorted({code for code in item_codes or [] if code})
	if not posting_date or not item_codes:
		return {}
	rows = frappe.db.sql(
		"""
		select i.item_code, e.name as entry, sum(i.qty) as qty, i.uom
		from `tabDaily Production Entry Item` i
		join `tabDaily Production Entry` e on e.name = i.parent
		where i.parenttype = 'Daily Production Entry'
			and e.docstatus = 1
			and e.posting_date = %(date)s
			and e.name != %(exclude)s
			and i.item_code in %(items)s
		group by i.item_code, e.name, i.uom
		order by e.name, i.item_code
		""",
		{"date": getdate(posting_date), "exclude": exclude or "", "items": item_codes},
		as_dict=True,
	)
	others = {}
	for r in rows:
		others.setdefault(r.item_code, []).append({"entry": r.entry, "qty": flt(r.qty), "uom": r.uom})
	return others


def already_entered_html(posting_date, others, names=None):
	names = names or {}
	lines = []
	for code, entries in others.items():
		label = frappe.bold(code) + (f" {frappe.utils.escape_html(names[code])}" if names.get(code) else "")
		found = ", ".join(
			f"{e['entry']}: {fmt_money(e['qty'], precision=0 if e['uom'] == UOM_NOS else 2)} {e['uom'] or ''}"
			for e in entries
		)
		lines.append(f"{label} — {found}")
	return (
		_("Already in a submitted entry for {0}:").format(frappe.bold(format_date(posting_date)))
		+ "<br>"
		+ "<br>".join(lines)
	)


@frappe.whitelist()
def get_already_entered(posting_date=None, item_codes=None, name=None):
	"""For the form: the same check as validate, as data + message (read permission needed)."""
	if not frappe.has_permission(DOCTYPE, "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if isinstance(item_codes, str):
		item_codes = frappe.parse_json(item_codes)
	others = other_submitted_entries(posting_date, item_codes, name)
	return {"items": others, "message": already_entered_html(posting_date, others) if others else ""}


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
