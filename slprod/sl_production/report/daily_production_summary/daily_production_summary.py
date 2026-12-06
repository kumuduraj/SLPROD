# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Excel replica of the "Daily Production Summary" sheet. All numbers come from
slprod.api.production.get_summary (same source as the dashboard).

Tree report: each Section is a parent row (indent 0) carrying the section totals, its items
are children (indent 1); the Grand Total is the last root row. The report JS pins the root rows
in the order Process Meat, Crumb, (No Section), Grand Total under any sort, so a sort only
reorders items inside their section; with no sort the rows are in Excel order (the hidden
_excel_no key records it, there is no visible "No" column).

Totals panel: the Grand Total row carries a hidden _panel list (section rows + Grand Total with
kg / Nos / Kg-UOM totals and today's kg), built here from the same get_summary call. The report
JS shows it as a sticky panel at the bottom of the page; nothing is re-summed in the browser.
There are no report_summary cards. The Grand Total row stays the last grid row (exports).

Blank, not zero: every row carries every column; a value that is zero or does not apply is
None (an empty cell, also in exports). Total rows never add quantities of different UOMs:
Weight, Sales Forecast (UOM), Opening (UOM), Total Qty and day Qty cells stay empty; kg columns
hold converted kg; the Nos and Kg-UOM sides have their own columns. Item Weight is always
shown (0 = data issue, highlighted by the JS).
"""

import datetime

import frappe
from frappe import _

from slprod.api.production import get_summary
from slprod.production import SECTION_ORDER, UOM_KG, UOM_NOS

MODE_QTY_KG = "Qty + Kg"
MODE_UOM = "Default UOM"
MODE_KG = "Kg"
MODES = (MODE_QTY_KG, MODE_UOM, MODE_KG)
GRAND_TOTAL_KEY = "__grand_total__"
# wide enough for the label + the header's sort/dropdown area (95 px truncated "20 Dec (UOM)")
DAY_WIDTH = {"qty": 125, "kg": 115}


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
	data[-1]["_panel"] = get_panel(summary)
	return columns, data, None, None, None


def day_columns(summary, mode):
	"""(fieldname, label, kind, date) per day; kind is 'qty' (output in the item's UOM) or 'kg'.
	Labels "1 Dec (UOM)" / "1 Dec (Kg)", month from the filter."""
	columns = []
	for d in range(1, summary["days_in_month"] + 1):
		date = datetime.date(summary["year"], summary["month_no"], d)
		day = f"{d} {_(date.strftime('%b'))}"
		if mode in (MODE_QTY_KG, MODE_UOM):
			columns.append((f"day_{d}", f"{day} ({_('UOM')})", "qty", date))
		if mode in (MODE_QTY_KG, MODE_KG):
			columns.append((f"day_kg_{d}", f"{day} ({_('Kg')})", "kg", date))
	return columns


def day_title(date):
	"""Header tooltip, e.g. "Tuesday, 1 December 2026"."""
	return f"{_(date.strftime('%A'))}, {date.day} {_(date.strftime('%B'))} {date.year}"


def number(fieldname, label, width, precision=2, fieldtype="Float"):
	column = {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "width": width}
	if fieldtype == "Float":
		column["precision"] = precision
	return column


def get_columns(summary, mode):
	columns = [
		{"fieldname": "item_code", "label": _("Item Code"), "fieldtype": "Data", "width": 105},
		{"fieldname": "item_name", "label": _("Description"), "fieldtype": "Data", "width": 260},
		{"fieldname": "section", "label": _("Section"), "fieldtype": "Data", "width": 125},
		{"fieldname": "category", "label": _("Cat"), "fieldtype": "Data", "width": 70},
		{"fieldname": "uom", "label": _("UOM"), "fieldtype": "Data", "width": 65},
		number("weight_gms", _("Weight (g)"), 105, fieldtype="Int"),
		number("forecast_qty", _("Sales Forecast (UOM)"), 175),
		number("forecast_kg", _("Sales Forecast Kg"), 160),
		number("opening_qty", _("Opening (UOM)"), 135),
	]
	for fieldname, label, kind, date in day_columns(summary, mode):
		column = number(fieldname, label, DAY_WIDTH[kind])
		column.update({"day_kind": kind, "day_title": day_title(date)})  # used by the report JS
		columns.append(column)
	columns += [
		number("output_qty", _("Total Qty"), 110),
		number("output_kg", _("Total Kg"), 115),
		number("balance_kg", _("To be Produced Kg"), 160),
		number("achievement_pct", _("Achievement %"), 135, fieldtype="Percent"),
		number("forecast_nos", _("Forecast Nos"), 125, fieldtype="Int"),
		number("output_nos", _("Output Nos"), 115, fieldtype="Int"),
		number("forecast_kg_uom", _("Forecast (Kg UOM)"), 160),
		number("output_kg_uom", _("Output (Kg UOM)"), 150),
	]
	return columns


def blank(value):
	"""Zero or nothing -> None (an empty cell)."""
	return value if value else None


def whole(value):
	"""Whole numbers as int (Weight, Nos: no decimals on screen or in the export); anything
	else is kept exactly as stored."""
	if isinstance(value, float) and value.is_integer():
		return int(value)
	return value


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
				"_excel_no": number_,  # Excel order = default (unsorted) order; not a column
				"item_code": row["item_code"],
				"item_name": row["item_name"] + (" " + _("(no forecast)") if row["no_forecast"] else ""),
				"section": row["section"],
				"category": row["category"],
				"uom": row["uom"],
				"weight_gms": whole(row["weight_gms"]),  # always shown, as stored; 0 is a data issue
				"forecast_qty": blank(row["forecast_qty"]),
				"forecast_kg": blank(row["forecast_kg"]),
				"opening_qty": blank(row["opening_qty"]),
				"output_qty": blank(row["output_qty"]),
				"output_kg": blank(row["output_kg"]),
				"balance_kg": row["balance_kg"] if row["forecast_kg"] else blank(row["balance_kg"]),
				"achievement_pct": row["achievement_pct"] if row["forecast_kg"] else None,
				"forecast_nos": whole(blank(row["forecast_qty"])) if is_nos else None,
				"output_nos": whole(blank(row["output_qty"])) if is_nos else None,
				"forecast_kg_uom": blank(row["forecast_qty"]) if is_kg else None,
				"output_kg_uom": blank(row["output_qty"]) if is_kg else None,
				"_row_type": "item",
				"_section": row["section"],
				"_today_day": today_day,
				"_has_forecast": 1 if row["forecast_kg"] else 0,
			}
			for fieldname, _label, _kind, _date in days:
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
		"forecast_nos": whole(blank(totals["forecast_nos"])),
		"output_nos": whole(blank(totals["output_nos"])),
		"forecast_kg_uom": blank(totals["forecast_kg_uom"]),
		"output_kg_uom": blank(totals["output_kg_uom"]),
		"_row_type": "total" if section is None else "section",
		"_section": section,
		"_today_day": today_day,
		"_has_forecast": 1 if totals["forecast_kg"] else 0,
	}
	for fieldname, _label, kind, _date in days:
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


def get_panel(summary):
	"""Rows of the sticky totals panel: one per section in the (filtered) result, (No Section)
	only if it has forecast or output, then the Grand Total. Same numbers as the grid's section
	and Grand Total rows; None = not applicable (no forecast for the month / today not in it)."""
	has_forecast = not summary["no_forecast"]
	kpis = summary["kpis"]
	today_day = kpis["today_day"] if kpis["today_in_month"] else None

	def r(value, digits=2):
		return None if value is None else round(value, digits)

	def line(totals, key, label, section, row_type):
		return {
			"key": key,
			"label": label,
			"section": section,
			"row_type": row_type,
			"forecast_kg": r(totals["forecast_kg"]) if has_forecast else None,
			"output_kg": r(totals["output_kg"]),
			"balance_kg": r(totals["balance_kg"]) if has_forecast else None,
			"achievement_pct": r(totals["achievement_pct"])
			if has_forecast and totals["forecast_kg"]
			else None,
			"today_kg": r(totals["day_kg"][today_day]) if today_day else None,
			"forecast_nos": r(totals["forecast_nos"], 0) if has_forecast else None,
			"output_nos": r(totals["output_nos"], 0),
			"forecast_kg_uom": r(totals["forecast_kg_uom"]) if has_forecast else None,
			"output_kg_uom": r(totals["output_kg_uom"]),
		}

	activity = ("forecast_kg", "output_kg", "forecast_nos", "output_nos", "forecast_kg_uom", "output_kg_uom")
	panel = []
	for s in summary["sections"]:
		if not s["section"] and not any(s[k] for k in activity):
			continue
		panel.append(line(s, section_key(s["section"]), s["label"], s["section"], "section"))
	panel.append(line(summary["totals"], GRAND_TOTAL_KEY, _("Grand Total"), None, "total"))
	return panel
