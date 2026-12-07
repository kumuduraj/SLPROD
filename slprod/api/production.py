# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""Production vs forecast summary - the single source for the report, the dashboard
and the number cards.

Per item:
	forecast_qty / forecast_kg / opening_qty / opening_kg  (Production Forecast of the month)
	day_<d> (qty in UOM) and day_kg_<d>                       (submitted Daily Production Entries)
	output_qty = sum of days; output_kg = sum of day kg (opening NOT included, as in the Excel)
	balance_kg = forecast_kg - output_kg; balance_qty = forecast_qty - output_qty
	achievement_pct = output_kg / forecast_kg * 100 (0 when forecast is 0)
Totals never add quantities of different UOMs: Nos side (Nos items), Kg side (Kg-UOM items in
their own qty) and converted kg (all items).
"""

import calendar
import datetime
import time

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, getdate, nowdate

from slprod.production import MONTHS, SECTION_ORDER, UOM_KG, UOM_NOS

NO_SECTION = ""
CATEGORY_ORDER = ("A", "B", "C", "D", "EX", "NA", "")


def check_read_access():
	if not (
		frappe.has_permission("Daily Production Entry", "read")
		or frappe.has_permission("Production Forecast", "read")
	):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def parse_period(year=None, month=None):
	today = getdate(nowdate())
	year = cint(year) or today.year
	if not month:
		month_no = today.month
	elif str(month).isdigit():
		month_no = cint(month)
	elif month in MONTHS:
		month_no = MONTHS.index(month) + 1
	else:
		frappe.throw(_("Invalid month: {0}").format(month))
	if not (1 <= month_no <= 12):
		frappe.throw(_("Invalid month: {0}").format(month))
	return year, month_no


def section_rank(section):
	return SECTION_ORDER.index(section) if section in SECTION_ORDER else len(SECTION_ORDER)


def empty_totals(days):
	return {
		"forecast_nos": 0.0,
		"output_nos": 0.0,
		"forecast_kg_uom": 0.0,
		"output_kg_uom": 0.0,
		"forecast_kg": 0.0,
		"opening_kg": 0.0,
		"output_kg": 0.0,
		"balance_kg": 0.0,
		"achievement_pct": None,
		"item_count": 0,
		"day_kg": {d: 0.0 for d in days},
		"day_nos": {d: 0.0 for d in days},
		"day_kg_uom": {d: 0.0 for d in days},
	}


def add_to_totals(totals, row, days):
	totals["item_count"] += 1
	totals["forecast_kg"] += row["forecast_kg"]
	totals["opening_kg"] += row["opening_kg"]
	totals["output_kg"] += row["output_kg"]
	if row["uom"] == UOM_NOS:
		totals["forecast_nos"] += row["forecast_qty"]
		totals["output_nos"] += row["output_qty"]
	elif row["uom"] == UOM_KG:
		totals["forecast_kg_uom"] += row["forecast_qty"]
		totals["output_kg_uom"] += row["output_qty"]
	for d in days:
		totals["day_kg"][d] += row[f"day_kg_{d}"] or 0.0
		if row["uom"] == UOM_NOS:
			totals["day_nos"][d] += row[f"day_{d}"] or 0.0
		elif row["uom"] == UOM_KG:
			totals["day_kg_uom"][d] += row[f"day_{d}"] or 0.0


def finish_totals(totals, has_forecast):
	totals["balance_kg"] = totals["forecast_kg"] - totals["output_kg"]
	if has_forecast and totals["forecast_kg"]:
		totals["achievement_pct"] = totals["output_kg"] / totals["forecast_kg"] * 100
	elif has_forecast:
		totals["achievement_pct"] = 0.0
	return totals


@frappe.whitelist()
def get_summary(year=None, month=None, section=None, category=None, item_code=None):
	check_read_access()
	started = time.perf_counter()

	year, month_no = parse_period(year, month)
	days_in_month = calendar.monthrange(year, month_no)[1]
	days = list(range(1, days_in_month + 1))
	from_date = datetime.date(year, month_no, 1)
	to_date = datetime.date(year, month_no, days_in_month)
	month_name = MONTHS[month_no - 1]

	forecast = frappe.db.get_value("Production Forecast", {"year": year, "month": month_name}, "name")

	# 1. forecast rows (one query, Excel/forecast order)
	forecast_rows = (
		frappe.db.sql(
			"""
			select item_code, item_name, section, category, uom, weight_gms,
				forecast_qty, forecast_kg, opening_qty, opening_kg, idx
			from `tabProduction Forecast Item`
			where parent = %s and parenttype = 'Production Forecast'
			order by idx
			""",
			forecast,
			as_dict=True,
		)
		if forecast
		else []
	)

	# 2. submitted entries aggregated by item + date (one query)
	entry_rows = frappe.db.sql(
		"""
		select i.item_code, e.posting_date, sum(i.qty) as qty, sum(i.qty_kg) as qty_kg
		from `tabDaily Production Entry Item` i
		join `tabDaily Production Entry` e on e.name = i.parent
		where i.parenttype = 'Daily Production Entry'
			and e.docstatus = 1
			and e.posting_date between %s and %s
		group by i.item_code, e.posting_date
		""",
		(from_date, to_date),
		as_dict=True,
	)

	output = {}
	for r in entry_rows:
		output.setdefault(r.item_code, {})[getdate(r.posting_date).day] = (flt(r.qty), flt(r.qty_kg))

	# 3. merge
	rows = []
	seen = set()
	for f in forecast_rows:
		seen.add(f.item_code)
		rows.append(make_row(f, output.get(f.item_code, {}), days, no_forecast=0))

	missing = [code for code in output if code not in seen]
	if missing:
		items = frappe.get_all(
			"Item",
			filters={"name": ("in", missing)},
			fields=[
				"name",
				"item_name",
				"custom_production_section as section",
				"custom_production_category as category",
				"stock_uom as uom",
				"custom_weight_gms as weight_gms",
			],
		)
		extra = []
		for item in items:
			base = frappe._dict(
				item, item_code=item.name, forecast_qty=0, forecast_kg=0, opening_qty=0, opening_kg=0
			)
			extra.append(make_row(base, output[item.name], days, no_forecast=1))
		extra.sort(key=lambda r: (section_rank(r["section"]), r["item_code"]))
		rows.extend(extra)

	# 4. filters (applied after the merge so totals and rows always agree)
	if section:
		rows = [r for r in rows if r["section"] == ("" if section == "(No Section)" else section)]
	if category:
		rows = [r for r in rows if r["category"] == ("" if category == "(Blank)" else category)]
	if item_code:
		rows = [r for r in rows if r["item_code"] == item_code]

	# 5. totals
	has_forecast = bool(forecast)
	grand = empty_totals(days)
	sections, categories = {}, {}
	for r in rows:
		add_to_totals(grand, r, days)
		add_to_totals(sections.setdefault(r["section"], empty_totals(days)), r, days)
		add_to_totals(categories.setdefault(r["category"], empty_totals(days)), r, days)
	finish_totals(grand, has_forecast)
	for t in (*sections.values(), *categories.values()):
		finish_totals(t, has_forecast)

	section_list = [
		{"section": s, "label": s or _("(No Section)"), **sections[s]}
		for s in sorted(sections, key=section_rank)
	]
	category_list = [
		{"category": c, "label": c or _("(Blank)"), **categories[c]}
		for c in sorted(categories, key=lambda c: (CATEGORY_ORDER.index(c) if c in CATEGORY_ORDER else 99, c))
	]

	result = {
		"year": year,
		"month": month_name,
		"month_no": month_no,
		"from_date": from_date,
		"to_date": to_date,
		"days_in_month": days_in_month,
		"day_labels": {d: datetime.date(year, month_no, d).strftime("%d-%b") for d in days},
		"forecast": forecast,
		"no_forecast": 0 if has_forecast else 1,
		"rows": rows,
		"sections": section_list,
		"categories": category_list,
		"totals": grand,
		"kpis": get_kpis(grand, year, month_no, days_in_month, has_forecast),
	}
	result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
	return result


def make_row(f, produced, days, no_forecast):
	weight = flt(f.weight_gms)
	row = {
		"item_code": f.item_code,
		"item_name": f.item_name,
		"section": f.section or NO_SECTION,
		"category": f.category or "",
		"uom": f.uom,
		"weight_gms": weight,
		"forecast_qty": flt(f.forecast_qty),
		"forecast_kg": flt(f.forecast_kg),
		"opening_qty": flt(f.opening_qty),
		"opening_kg": flt(f.opening_kg),
		"no_forecast": no_forecast,
	}
	output_qty = output_kg = 0.0
	for d in days:
		qty, qty_kg = produced.get(d, (None, None))
		row[f"day_{d}"] = qty
		row[f"day_kg_{d}"] = qty_kg
		output_qty += qty or 0.0
		output_kg += qty_kg or 0.0
	row["output_qty"] = output_qty
	row["output_kg"] = output_kg
	row["balance_qty"] = row["forecast_qty"] - output_qty
	row["balance_kg"] = row["forecast_kg"] - output_kg
	row["achievement_pct"] = output_kg / row["forecast_kg"] * 100 if row["forecast_kg"] else 0.0
	return row


def get_kpis(grand, year, month_no, days_in_month, has_forecast):
	today = getdate(nowdate())
	in_month = today.year == year and today.month == month_no
	month_start = datetime.date(year, month_no, 1)
	if in_month:
		remaining_days = days_in_month - today.day + 1  # including today
	elif today < month_start:
		remaining_days = days_in_month
	else:
		remaining_days = 0  # month ended
	return {
		"forecast_kg": grand["forecast_kg"] if has_forecast else None,
		"output_kg": grand["output_kg"],
		"balance_kg": grand["balance_kg"] if has_forecast else None,
		"achievement_pct": grand["achievement_pct"],
		"today": str(today),
		"today_in_month": 1 if in_month else 0,
		"today_day": today.day if in_month else None,
		"today_kg": grand["day_kg"].get(today.day, 0.0) if in_month else None,
		"remaining_days": remaining_days,
		"run_rate_kg": (grand["balance_kg"] / remaining_days) if (has_forecast and remaining_days) else None,
		"avg_required_kg": (grand["forecast_kg"] / days_in_month) if has_forecast else None,
	}


# ---------------------------------------------------------------- number cards
#
# The methods return the finished text. A v16 number card shows a string result as-is
# (number_card_widget.js get_number_for_custom_card: `else { this.formatted_number = res; }`),
# while a {value, fieldtype} result goes through set_formatted_number(), which shortens it with
# frappe.utils.shorten_number(value, country, 5) ("43.480 K") unless the card has
# show_full_number set. Numbers use the system number format with 2 decimals.


def _current():
	today = getdate(nowdate())
	return get_summary(today.year, today.month)


def format_2dp(value):
	# fmt_money without a currency = system number format; unlike format_value it keeps
	# the decimals on zero ("0.00", not "0")
	return fmt_money(flt(value, 2), precision=2)


@frappe.whitelist()
def number_card_today_output_kg(filters=None):
	return f"{format_2dp(_current()['kpis']['today_kg'])} kg"


@frappe.whitelist()
def number_card_mtd_output_kg(filters=None):
	return f"{format_2dp(_current()['kpis']['output_kg'])} kg"


@frappe.whitelist()
def number_card_mtd_achievement(filters=None):
	pct = _current()["kpis"]["achievement_pct"]
	if pct is None:
		return "—"
	return f"{format_2dp(pct)} %"
