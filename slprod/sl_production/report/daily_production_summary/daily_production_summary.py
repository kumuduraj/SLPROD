# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Excel replica of the "Daily Production Summary" sheet. All numbers come from
slprod.api.production.get_summary (same source as the dashboard).

Tree report: each Section is a parent row (indent 0) carrying the section totals, its items
are children (indent 1). Column sorts in the v16 datatable rank siblings only, so totals never
mix with items. The Grand Total is the last root row; the report JS keeps it at the bottom
under any sort. Grand totals are also returned as report_summary cards.

Total rows never add quantities of different UOMs: Weight, Sales Forecast (UOM), Opening,
Total Qty and day "Qty" cells stay blank; kg columns hold converted kg; the Nos and Kg-UOM
sides have their own columns.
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
DAY_WIDTH = 90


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
	return get_columns(summary, mode), get_data(summary, mode), None, None, get_report_summary(summary)


def day_columns(summary, mode):
	"""(fieldname, label, kind) per day; kind is 'qty' or 'kg'."""
	columns = []
	for d in range(1, summary["days_in_month"] + 1):
		label = summary["day_labels"][d]
		if mode == MODE_QTY_KG:
			columns.append((f"day_{d}", f"{label} {_('Qty')}", "qty"))
			columns.append((f"day_kg_{d}", f"{label} {_('Kg')}", "kg"))
		elif mode == MODE_KG:
			columns.append((f"day_kg_{d}", label, "kg"))
		else:
			columns.append((f"day_{d}", label, "qty"))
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


def blank_if_zero(value):
	return value if value else None


def section_key(section):
	return f"section::{section}"


def get_data(summary, mode):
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
				sections[section],
				sections[section]["label"],
				section,
				section_key(section),
				days,
				today_day,
				has_forecast,
			)
		)
		for row in rows_by_section[section]:
			number_ += 1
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
				"weight_gms": row["weight_gms"],
				"forecast_qty": row["forecast_qty"],
				"forecast_kg": row["forecast_kg"],
				"opening_qty": row["opening_qty"],
				"output_qty": row["output_qty"],
				"output_kg": row["output_kg"],
				"balance_kg": row["balance_kg"],
				"achievement_pct": row["achievement_pct"] if row["forecast_kg"] else None,
				"forecast_nos": row["forecast_qty"] if row["uom"] == UOM_NOS else None,
				"output_nos": row["output_qty"] if row["uom"] == UOM_NOS else None,
				"forecast_kg_uom": row["forecast_qty"] if row["uom"] == UOM_KG else None,
				"output_kg_uom": row["output_qty"] if row["uom"] == UOM_KG else None,
				"_row_type": "item",
				"_section": row["section"],
				"_today_day": today_day,
				"_has_forecast": 1 if row["forecast_kg"] else 0,
			}
			for fieldname, _label, _kind in days:
				line[fieldname] = blank_if_zero(row[fieldname])
			data.append(line)

	data.append(
		total_line(summary["totals"], _("Grand Total"), None, GRAND_TOTAL_KEY, days, today_day, has_forecast)
	)
	return [round_values(line) for line in data]


def round_values(line):
	"""Drop float noise (e.g. 43478.47000000002) so exports carry clean numbers."""
	for key, value in line.items():
		if isinstance(value, float):
			line[key] = round(value, 2 if key == "achievement_pct" else 3)
	return line


def total_line(totals, label, section, key, days, today_day, has_forecast):
	"""A section parent row (section given) or the Grand Total row (section None)."""
	line = {
		"row_key": key,
		"parent_key": None,
		"indent": 0,
		"item_name": label,
		"section": section if section is not None else "",
		"forecast_kg": totals["forecast_kg"],
		"output_kg": totals["output_kg"],
		"balance_kg": totals["balance_kg"],
		"achievement_pct": totals["achievement_pct"] if totals["forecast_kg"] else None,
		"forecast_nos": totals["forecast_nos"],
		"output_nos": totals["output_nos"],
		"forecast_kg_uom": totals["forecast_kg_uom"],
		"output_kg_uom": totals["output_kg_uom"],
		"_row_type": "total" if section is None else "section",
		"_section": section,
		"_today_day": today_day,
		"_has_forecast": 1 if has_forecast else 0,
	}
	if not has_forecast:
		line["forecast_kg"] = line["balance_kg"] = None
	for fieldname, _label, kind in days:
		day = int(fieldname.rsplit("_", 1)[1])
		line[fieldname] = blank_if_zero(totals["day_kg"][day]) if kind == "kg" else None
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

	def card(label, value, datatype="Float", indicator="Grey"):
		if isinstance(value, str):
			datatype = "Data"
		return {"label": label, "value": value, "datatype": datatype, "indicator": indicator}

	return [
		card(_("Grand Total · Forecast Kg"), t["forecast_kg"] if has_forecast else "—"),
		card(_("Output Kg"), t["output_kg"], indicator="Blue"),
		card(_("To be Produced Kg"), t["balance_kg"] if has_forecast else "—"),
		card(_("Achievement %"), pct if pct is not None else "—", "Percent", indicator),
		card(_("Forecast Nos"), t["forecast_nos"] if has_forecast else "—"),
		card(_("Output Nos"), t["output_nos"]),
		card(_("Forecast (Kg UOM)"), t["forecast_kg_uom"] if has_forecast else "—"),
		card(_("Output (Kg UOM)"), t["output_kg_uom"]),
	]
