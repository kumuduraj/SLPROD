# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Excel replica of the "Daily Production Summary" sheet. All numbers come from
slprod.api.production.get_summary (same source as the dashboard).

Tree report: each Section is a parent row (indent 0) carrying the section totals, its items
are children (indent 1); the Grand Total is the last root row. The report JS pins the root rows
in the order Process Meat, Crumb, (No Section), Grand Total under any sort, so a sort only
reorders items inside their section. Grand totals are also returned as report_summary cards.

Blank, not zero: every row carries every column; a value that is zero or does not apply is
None (an empty cell, also in exports). Total rows never add quantities of different UOMs:
Weight, Sales Forecast (UOM), Opening (UOM), Total Qty and day Qty cells stay empty; kg columns
hold converted kg; the Nos and Kg-UOM sides have their own columns. Item Weight is always
shown (0 = data issue, highlighted by the JS).
"""

import frappe
from frappe import _

from slprod.api.production import get_summary
from slprod.production import SECTION_ORDER, UOM_KG, UOM_NOS

MODE_QTY_KG = "Qty + Kg"
MODE_UOM = "Default UOM"
MODE_KG = "Kg"
MODES = (MODE_QTY_KG, MODE_UOM, MODE_KG)
GRAND_TOTAL_KEY = "__grand_total__"
DAY_WIDTH = 80


def execute(filters=None):
	filters = frappe._dict(filters or {})
	mode = filters.get("show_daily_as") or MODE_QTY_KG
	if mode not in MODES:
		mode = MODE_QTY_KG
	summary = get_summary(
		filters.get("year"),
		filters.get("month"),
		filters.get("section"),
		filters.get("category"),
		filters.get("item_code"),
	)
	columns = get_columns(summary, mode)
	data = get_data(summary, mode, [c["fieldname"] for c in columns])
	return columns, data, None, None, get_report_summary(summary)


def day_columns(summary, mode):
	"""(fieldname, label, kind) per day; kind is 'qty' or 'kg'. Labels "01 Qty" / "01 Kg"
	(the month is in the filters)."""
	columns = []
	for d in range(1, summary["days_in_month"] + 1):
		if mode in (MODE_QTY_KG, MODE_UOM):
			columns.append((f"day_{d}", f"{d:02d} {_('Qty')}", "qty"))
		if mode in (MODE_QTY_KG, MODE_KG):
			columns.append((f"day_kg_{d}", f"{d:02d} {_('Kg')}", "kg"))
	return columns


def number(fieldname, label, width, precision=2, fieldtype="Float"):
	column = {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "width": width}
	if fieldtype == "Float":
		column["precision"] = precision
	return column


def get_columns(summary, mode):
	columns = [
		{"fieldname": "row_no", "label": _("No"), "fieldtype": "Int", "width": 70},
		{"fieldname": "item_code", "label": _("Item Code"), "fieldtype": "Data", "width": 105},
		{"fieldname": "item_name", "label": _("Description"), "fieldtype": "Data", "width": 260},
		{"fieldname": "section", "label": _("Section"), "fieldtype": "Data", "width": 125},
		{"fieldname": "category", "label": _("Cat"), "fieldtype": "Data", "width": 55},
		{"fieldname": "uom", "label": _("UOM"), "fieldtype": "Data", "width": 65},
		number("weight_gms", _("Weight (g)"), 105, precision=0),
		number("forecast_qty", _("Sales Forecast (UOM)"), 175),
		number("forecast_kg", _("Sales Forecast Kg"), 160),
		number("opening_qty", _("Opening (UOM)"), 135),
	]
	for fieldname, label, _kind in day_columns(summary, mode):
		columns.append(number(fieldname, label, DAY_WIDTH))
	columns += [
		number("output_qty", _("Total Qty"), 110),
		number("output_kg", _("Total Kg"), 115),
		number("balance_kg", _("To be Produced Kg"), 160),
		number("achievement_pct", _("Achievement %"), 135, fieldtype="Percent"),
		number("forecast_nos", _("Forecast Nos"), 125, precision=0),
		number("output_nos", _("Output Nos"), 115, precision=0),
		number("forecast_kg_uom", _("Forecast (Kg UOM)"), 160),
		number("output_kg_uom", _("Output (Kg UOM)"), 150),
	]
	return columns


def blank(value):
	"""Zero or nothing -> None (an empty cell)."""
	return value if value else None


def section_key(section):
	return f"section::{section}"


def get_data(summary, mode, fieldnames):
	kpis = summary["kpis"]
	today_day = kpis["today_day"] if kpis["today_in_month"] else None
	has_forecast = not summary["no_forecast"]
	days = day_columns(summary, mode)
	sections = {s["section"]: s for s in summary["sections"]}

	rows_by_section = {}
	for row in summary["rows"]:
		rows_by_section.setdefault(row["section"], []).append(row)
	order = sorted(rows_by_section, key=lambda s: SECTION_ORDER.index(s) if s in SECTION_ORDER else 99)

	data = []
	number_ = 0
	for section in order:
		data.append(
			total_line(
				sections[section], sections[section]["label"], section, section_key(section), days, today_day
			)
		)
		for row in rows_by_section[section]:
			number_ += 1
			is_nos, is_kg = row["uom"] == UOM_NOS, row["uom"] == UOM_KG
			line = {
				"row_key": row["item_code"],
				"parent_key": section_key(section),
				"indent": 1,
				"row_no": number_,
				"item_code": row["item_code"],
				"item_name": row["item_name"] + (" " + _("(no forecast)") if row["no_forecast"] else ""),
				"section": row["section"],
				"category": row["category"],
				"uom": row["uom"],
				"weight_gms": row["weight_gms"],  # always shown; 0 is a data issue
				"forecast_qty": blank(row["forecast_qty"]),
				"forecast_kg": blank(row["forecast_kg"]),
				"opening_qty": blank(row["opening_qty"]),
				"output_qty": blank(row["output_qty"]),
				"output_kg": blank(row["output_kg"]),
				"balance_kg": row["balance_kg"] if row["forecast_kg"] else blank(row["balance_kg"]),
				"achievement_pct": row["achievement_pct"] if row["forecast_kg"] else None,
				"forecast_nos": blank(row["forecast_qty"]) if is_nos else None,
				"output_nos": blank(row["output_qty"]) if is_nos else None,
				"forecast_kg_uom": blank(row["forecast_qty"]) if is_kg else None,
				"output_kg_uom": blank(row["output_qty"]) if is_kg else None,
				"_row_type": "item",
				"_section": row["section"],
				"_today_day": today_day,
				"_has_forecast": 1 if row["forecast_kg"] else 0,
			}
			for fieldname, _label, _kind in days:
				line[fieldname] = blank(row[fieldname])
			data.append(line)

	grand = total_line(summary["totals"], _("Grand Total"), None, GRAND_TOTAL_KEY, days, today_day)
	data.append(grand)
	if not has_forecast:
		for line in data:
			if line["_row_type"] != "item":
				line["achievement_pct"] = line["balance_kg"] = None
	return [complete(line, fieldnames) for line in data]


def total_line(totals, label, section, key, days, today_day):
	"""A section parent row (section given) or the Grand Total row (section None).
	Columns that would mix UOMs are left out here and filled with None by complete()."""
	line = {
		"row_key": key,
		"parent_key": None,
		"indent": 0,
		"item_name": label,
		"section": section,
		"forecast_kg": blank(totals["forecast_kg"]),
		"output_kg": blank(totals["output_kg"]),
		"balance_kg": blank(totals["balance_kg"]),
		"achievement_pct": totals["achievement_pct"] if totals["forecast_kg"] else None,
		"forecast_nos": blank(totals["forecast_nos"]),
		"output_nos": blank(totals["output_nos"]),
		"forecast_kg_uom": blank(totals["forecast_kg_uom"]),
		"output_kg_uom": blank(totals["output_kg_uom"]),
		"_row_type": "total" if section is None else "section",
		"_section": section,
		"_today_day": today_day,
		"_has_forecast": 1 if totals["forecast_kg"] else 0,
	}
	for fieldname, _label, kind in days:
		if kind == "kg":
			line[fieldname] = blank(totals["day_kg"][int(fieldname.rsplit("_", 1)[1])])
	return line


def complete(line, fieldnames):
	"""Every column present (None = empty cell) and float noise dropped, e.g. 43478.47000000002."""
	for fieldname in fieldnames:
		line.setdefault(fieldname, None)
	for key, value in line.items():
		if isinstance(value, float):
			line[key] = round(value, 2 if key == "achievement_pct" else 3)
	return line


def get_report_summary(summary):
	t = summary["totals"]
	has_forecast = not summary["no_forecast"]
	pct = t["achievement_pct"]
	if pct is None:
		indicator = "Grey"
	elif pct >= 90:
		indicator = "Green"
	elif pct >= 50:
		indicator = "Orange"
	else:
		indicator = "Red"

	def fmt(value, precision=2, fieldtype="Float"):
		if value is None:
			return "—"
		return frappe.format_value(value, {"fieldtype": fieldtype, "precision": precision})

	def card(label, value, indicator="Grey"):
		# pre-formatted text: the summary widget has no precision setting
		return {"label": label, "value": value, "datatype": "Data", "indicator": indicator}

	return [
		card(_("Forecast Kg"), fmt(t["forecast_kg"] if has_forecast else None)),
		card(_("Output Kg"), fmt(t["output_kg"]), "Blue"),
		card(_("To be Produced Kg"), fmt(t["balance_kg"] if has_forecast else None)),
		card(_("Achievement %"), fmt(pct, 2, "Percent"), indicator),
		card(_("Forecast Nos"), fmt(t["forecast_nos"] if has_forecast else None, 0)),
		card(_("Output Nos"), fmt(t["output_nos"], 0)),
		card(_("Forecast (Kg UOM)"), fmt(t["forecast_kg_uom"] if has_forecast else None)),
		card(_("Output (Kg UOM)"), fmt(t["output_kg_uom"])),
	]
