# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Excel replica of the "Daily Production Summary" sheet. All numbers come from
slprod.api.production.get_summary (same source as the dashboard)."""

import frappe
from frappe import _

from slprod.api.production import get_summary
from slprod.production import SECTION_ORDER


def execute(filters=None):
	filters = frappe._dict(filters or {})
	summary = get_summary(
		filters.get("year"),
		filters.get("month"),
		filters.get("section"),
		filters.get("category"),
		filters.get("item_code"),
	)
	show_kg = filters.get("show_daily_as") == "Kg"
	return get_columns(summary, show_kg), get_data(summary, show_kg)


def day_fields(summary):
	return [(d, f"day_{d}") for d in range(1, summary["days_in_month"] + 1)]


def get_columns(summary, show_kg):
	columns = [
		{"fieldname": "row_no", "label": _("No"), "fieldtype": "Int", "width": 50},
		{"fieldname": "section", "label": _("Section"), "fieldtype": "Data", "width": 110},
		{"fieldname": "item_code", "label": _("Item Code"), "fieldtype": "Data", "width": 95},
		{"fieldname": "item_name", "label": _("Description"), "fieldtype": "Data", "width": 230},
		{"fieldname": "category", "label": _("Cat"), "fieldtype": "Data", "width": 50},
		{"fieldname": "uom", "label": _("UOM"), "fieldtype": "Data", "width": 55},
		{
			"fieldname": "weight_gms",
			"label": _("Weight (GMS)"),
			"fieldtype": "Float",
			"precision": 0,
			"width": 80,
		},
		{
			"fieldname": "forecast_qty",
			"label": _("Sales Forecast"),
			"fieldtype": "Float",
			"precision": 2,
			"width": 95,
		},
		{
			"fieldname": "forecast_kg",
			"label": _("Sales Forecast KG"),
			"fieldtype": "Float",
			"precision": 2,
			"width": 110,
		},
		{
			"fieldname": "opening_qty",
			"label": _("Opening"),
			"fieldtype": "Float",
			"precision": 2,
			"width": 80,
		},
	]
	for d, fieldname in day_fields(summary):
		columns.append(
			{
				"fieldname": fieldname,
				"label": summary["day_labels"][d],
				"fieldtype": "Float",
				"precision": 2,
				"width": 75,
			}
		)
	columns += [
		{
			"fieldname": "output_qty",
			"label": _("Total Qty (UOM)"),
			"fieldtype": "Float",
			"precision": 2,
			"width": 100,
		},
		{
			"fieldname": "output_kg",
			"label": _("Total Kg"),
			"fieldtype": "Float",
			"precision": 2,
			"width": 100,
		},
		{
			"fieldname": "balance_kg",
			"label": _("To be Produced (Kg)"),
			"fieldtype": "Float",
			"precision": 2,
			"width": 120,
		},
		{"fieldname": "achievement_pct", "label": _("Achievement %"), "fieldtype": "Percent", "width": 105},
	]
	return columns


def blank_if_zero(value):
	return value if value else None


def get_data(summary, show_kg):
	kpis = summary["kpis"]
	today_field = f"day_{kpis['today_day']}" if kpis["today_in_month"] else None
	has_forecast = not summary["no_forecast"]
	days = day_fields(summary)
	sections = {s["section"]: s for s in summary["sections"]}

	rows_by_section = {}
	for row in summary["rows"]:
		rows_by_section.setdefault(row["section"], []).append(row)
	order = sorted(rows_by_section, key=lambda s: SECTION_ORDER.index(s) if s in SECTION_ORDER else 99)

	data = []
	number = 0
	for section in order:
		for row in rows_by_section[section]:
			number += 1
			line = {
				"row_no": number,
				"section": row["section"],
				"item_code": row["item_code"],
				"item_name": row["item_name"] + (" " + _("(no forecast)") if row["no_forecast"] else ""),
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
				"_today_field": today_field,
				"_has_forecast": 1 if row["forecast_kg"] else 0,
			}
			for d, fieldname in days:
				value = row[f"day_kg_{d}"] if show_kg else row[fieldname]
				line[fieldname] = blank_if_zero(value)
			data.append(line)
		data.append(
			total_line(
				sections[section],
				sections[section]["label"],
				"subtotal",
				days,
				show_kg,
				today_field,
				has_forecast,
			)
		)

	data.append(
		total_line(summary["totals"], _("Grand Total"), "total", days, show_kg, today_field, has_forecast)
	)
	return data


def total_line(totals, label, row_type, days, show_kg, today_field, has_forecast):
	"""Both sides, never mixing UOMs: Nos and Kg-UOM quantities are shown in the description;
	the numeric kg columns hold converted kg for all items."""
	sides = _("Nos: forecast {0} / output {1} · Kg-UOM: forecast {2} / output {3}").format(
		frappe.format(totals["forecast_nos"], {"fieldtype": "Float", "precision": 0}),
		frappe.format(totals["output_nos"], {"fieldtype": "Float", "precision": 0}),
		frappe.format(totals["forecast_kg_uom"], {"fieldtype": "Float", "precision": 2}),
		frappe.format(totals["output_kg_uom"], {"fieldtype": "Float", "precision": 2}),
	)
	line = {
		"section": label,
		"item_name": sides,
		"forecast_kg": totals["forecast_kg"],
		"output_kg": totals["output_kg"],
		"balance_kg": totals["balance_kg"],
		"achievement_pct": totals["achievement_pct"],
		"row_type": row_type,
		"bold": 1,
		"_today_field": today_field,
		"_has_forecast": 1 if has_forecast else 0,
	}
	for d, fieldname in days:
		line[fieldname] = blank_if_zero(totals["day_kg"][d]) if show_kg else None
	return line
