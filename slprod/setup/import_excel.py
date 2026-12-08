# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""One-time, idempotent import of the Excel "Daily Production Summary Report", sheet 02.12.

bench --site <site> execute slprod.setup.import_excel.run \
	--kwargs "{'path': '/home/rajerp/cc-tmp/Daily_Production_Summary_Report.xlsx', 'dry_run': 1}"
bench --site <site> execute slprod.setup.import_excel.verify

Only cached cell values are read (data_only=True): the workbook has external links.
Creates/updates Items (production fields only), Production Forecast PF-2026-12 and one
submitted Daily Production Entry per day with output. No stock transactions are made.

replace_entries=1 (0.1.10): only (re)creates the daily entries from the file, e.g. a newer copy of
the same workbook. Items and the forecast must already match the file and no draft / submitted
entry may exist on a date in the file (cancel and delete those first); otherwise nothing is written.

bench --site <site> execute slprod.setup.import_excel.run \
	--kwargs "{'path': '/home/rajerp/cc-tmp/Daily_Production_Summary_Report_2026-12-08.xlsx', 'replace_entries': 1, 'dry_run': 1}"
"""

import datetime

import frappe
from frappe.utils import cstr, flt

SHEET = "02.12"
FIRST_ROW, LAST_ROW, HEADER_ROW = 4, 316, 3
YEAR, MONTH = 2026, "December"
REMARK = "Imported from Excel 02.12"
REPLACE_REMARK = "Imported from Excel 2026-12-08"  # replace_entries default (second workbook)
ITEM_GROUP = "Products"
UOM_MAP = {"kg": "Kg", "1kg": "Kg", "nos": "Nos", "250g": "Nos"}
GRAM_UOMS = {"250g": 250}
# column letters -> 1-based index
COL = {
	"section": 3,
	"code": 4,
	"name": 5,
	"cat": 6,
	"uom": 7,
	"weight": 8,
	"forecast_kg": 9,
	"forecast": 10,
	"opening": 11,
}
FIRST_DAY_COL, LAST_DAY_COL = 12, 42  # L .. AP = 2026-12-01 .. 2026-12-31


def run(path, sheet=SHEET, dry_run=1, replace_entries=0, remark=None):
	dry_run = int(dry_run)
	frappe.only_for("System Manager")
	data = read_sheet(path, sheet)
	plan = build_plan(data)
	if int(replace_entries):
		return run_replace_entries(plan, dry_run, remark or REPLACE_REMARK)
	print_plan(plan, dry_run)
	if dry_run:
		frappe.db.rollback()
		return "dry run: nothing written"

	frappe.flags.mute_messages = True
	try:
		result = {
			"items": apply_items(plan),
			"forecast": apply_forecast(plan),
			"entries": apply_entries(plan),
		}
	finally:
		frappe.flags.mute_messages = False
	frappe.db.commit()
	print("\nRESULT:", frappe.as_json(result, indent=1))
	return result


# ---------------------------------------------------------------- read


def read_sheet(path, sheet):
	import openpyxl

	wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
	ws = wb[sheet]
	grid = list(ws.iter_rows(min_row=HEADER_ROW, max_row=LAST_ROW, values_only=True))
	wb.close()

	header = grid[0]
	dates = {}
	for col in range(FIRST_DAY_COL, LAST_DAY_COL + 1):
		value = header[col - 1]
		if not isinstance(value, datetime.datetime | datetime.date):
			frappe.throw(f"Row {HEADER_ROW} column {col}: expected a date, got {value!r}")
		dates[col] = value.date() if isinstance(value, datetime.datetime) else value
	if dates[FIRST_DAY_COL] != datetime.date(YEAR, 12, 1) or dates[LAST_DAY_COL] != datetime.date(
		YEAR, 12, 31
	):
		frappe.throw("Day columns are not 2026-12-01 .. 2026-12-31")

	rows = []
	for offset, values in enumerate(grid[FIRST_ROW - HEADER_ROW :], start=FIRST_ROW):
		code = cstr(values[COL["code"] - 1]).strip()
		if not code or code == "None":
			continue
		raw_uom = cstr(values[COL["uom"] - 1]).strip()
		raw_weight = values[COL["weight"] - 1]
		rows.append(
			frappe._dict(
				row=offset,
				code=code,
				name=cstr(values[COL["name"] - 1]).strip() or code,
				section=cstr(values[COL["section"] - 1]).strip() if values[COL["section"] - 1] else "",
				cat=cstr(values[COL["cat"] - 1]).strip() if values[COL["cat"] - 1] else "",
				raw_uom=raw_uom,
				uom=UOM_MAP.get(raw_uom.lower(), raw_uom),
				raw_weight=raw_weight,
				weight=flt(raw_weight)
				if raw_weight not in (None, "")
				else flt(GRAM_UOMS.get(raw_uom.lower())),
				excel_forecast_kg=flt(values[COL["forecast_kg"] - 1]),
				forecast=values[COL["forecast"] - 1],
				opening=values[COL["opening"] - 1],
				days={
					dates[col]: values[col - 1]
					for col in range(FIRST_DAY_COL, LAST_DAY_COL + 1)
					if values[col - 1] not in (None, "")
				},
			)
		)
	return rows


# ---------------------------------------------------------------- plan


def build_plan(rows):
	codes = [r.code for r in rows]
	duplicates = sorted({c for c in codes if codes.count(c) > 1})
	if duplicates:
		frappe.throw(f"Duplicate product codes in sheet: {duplicates}")
	bad_uoms = sorted({r.raw_uom for r in rows if r.uom not in ("Kg", "Nos")})
	if bad_uoms:
		frappe.throw(f"Unknown UOM values: {bad_uoms}")

	existing = {
		d.name: d
		for d in frappe.get_all(
			"Item",
			filters={"name": ("in", codes)},
			fields=[
				"name",
				"stock_uom",
				"custom_is_production_item",
				"custom_production_section",
				"custom_production_category",
				"custom_weight_gms",
			],
		)
	}
	sle_items = set(
		frappe.get_all(
			"Stock Ledger Entry", filters={"item_code": ("in", codes)}, pluck="item_code", distinct=True
		)
	)

	issues = frappe._dict(
		missing_weight=[r for r in rows if r.weight <= 0],
		blank_section=[r for r in rows if not r.section],
		kg_weight_not_1000=[r for r in rows if r.uom == "Kg" and r.weight > 0 and r.weight != 1000],
		uom_normalised=[r for r in rows if r.raw_uom != r.uom],
		non_whole_nos=[
			(r, label, value)
			for r in rows
			if r.uom == "Nos"
			for label, value in [("forecast", r.forecast), ("opening", r.opening), *r.days.items()]
			if isinstance(value, float) and not value.is_integer()
		],
		uom_conflicts=[r for r in rows if r.code in existing and existing[r.code].stock_uom != r.uom],
		blank_category=[r for r in rows if not r.cat],
	)

	entries = {}
	skipped = []
	for r in rows:
		for date, qty in r.days.items():
			if flt(qty) <= 0:
				continue
			if r.weight <= 0:
				skipped.append((r, date, qty))
				continue
			entries.setdefault(date, []).append((r, flt(qty)))

	return frappe._dict(
		rows=rows,
		existing=existing,
		sle_items=sle_items,
		to_create=[r for r in rows if r.code not in existing],
		to_update=[r for r in rows if r.code in existing and item_changes(existing[r.code], r)],
		issues=issues,
		entries=dict(sorted(entries.items())),
		skipped=skipped,
	)


def item_changes(item, r):
	wanted = {
		"custom_is_production_item": 1,
		"custom_production_section": r.section,
		"custom_production_category": r.cat,
		"custom_weight_gms": r.weight,
	}
	return {
		k: v
		for k, v in wanted.items()
		if (
			flt(item.get(k)) != flt(v)
			if k in ("custom_weight_gms", "custom_is_production_item")
			else cstr(item.get(k)) != cstr(v)
		)
	}


def print_plan(plan, dry_run):
	rows = plan.rows
	print(
		f"\n=== {'DRY RUN' if dry_run else 'IMPORT'}: {len(rows)} product rows (sheet {SHEET}, rows {FIRST_ROW}-{LAST_ROW})"
	)
	counts = {}
	for r in plan.to_create:
		key = (r.section or "(blank)", r.uom)
		counts[key] = counts.get(key, 0) + 1
	print(
		f"Items to create: {len(plan.to_create)}  | to update (production fields): {len(plan.to_update)}  | unchanged: {len(rows) - len(plan.to_create) - len(plan.to_update)}"
	)
	for (section, uom), n in sorted(counts.items()):
		print(f"   {section:14} {uom:4} {n}")

	print(
		f"Forecast PF-{YEAR}-12 rows: {len(rows)} | rows with forecast > 0: {sum(1 for r in rows if flt(r.forecast) > 0)} | rows with opening > 0: {sum(1 for r in rows if flt(r.opening) > 0)}"
	)
	print("Daily Production Entries (one per date, submitted):")
	for date, lines in plan.entries.items():
		existing = existing_entry(date)
		print(
			f"   {date}  rows={len(lines):3}  kg={sum(q * r.weight / 1000 for r, q in lines):12,.2f}  {'(exists: ' + existing + ' -> skip)' if existing else ''}"
		)

	issues = plan.issues
	table(
		"Missing weight (blank or 0) -> created with weight 0, kg = 0",
		issues.missing_weight,
		lambda r: f"{r.code:9} {r.uom:4} {r.section or '(blank)':13} raw={r.raw_weight!r}",
	)
	table("Blank Section", issues.blank_section, lambda r: f"{r.code:9} {r.uom:4} {r.name}")
	table(
		"Kg-UOM items with weight != 1000 (kg = qty x weight / 1000, as in Excel)",
		issues.kg_weight_not_1000,
		lambda r: f"{r.code:9} raw_uom={r.raw_uom:4} weight={r.weight:g}  {r.name}",
	)
	table(
		"UOM normalisation applied",
		issues.uom_normalised,
		lambda r: f"{r.code:9} {r.raw_uom!r:7} -> {r.uom}  weight={r.weight:g}",
	)
	table(
		"Nos quantities that are not whole numbers (not rounded)",
		issues.non_whole_nos,
		lambda x: f"{x[0].code:9} {x[1]!s:10} {x[2]}",
	)
	table(
		"Existing Items whose stock_uom differs (stock_uom NOT changed)",
		issues.uom_conflicts,
		lambda r: (
			f"{r.code:9} item={plan.existing[r.code].stock_uom} excel={r.uom} has_SLE={r.code in plan.sle_items}"
		),
	)
	print(f"\nBlank Category: {len(issues.blank_category)} items (left blank)")
	table(
		"Skipped daily rows (item has no weight)", plan.skipped, lambda x: f"{x[0].code:9} {x[1]} qty={x[2]}"
	)


def table(title, rows, fmt):
	print(f"\n--- {title}: {len(rows)}")
	for row in rows:
		print("   " + fmt(row))


# ---------------------------------------------------------------- apply


def apply_items(plan):
	created, updated = [], []
	for r in plan.to_create:
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": r.code,
				"item_name": r.name,
				"item_group": ITEM_GROUP,
				"stock_uom": r.uom,
				"is_stock_item": 1,
				"include_item_in_manufacturing": 1,
				"custom_is_production_item": 1,
				"custom_production_section": r.section,
				"custom_production_category": r.cat,
				"custom_weight_gms": r.weight,
			}
		).insert()
		created.append(r.code)
	for r in plan.to_update:
		doc = frappe.get_doc("Item", r.code)
		doc.update(item_changes(plan.existing[r.code], r))
		doc.save()
		updated.append(r.code)
	return {"created": len(created), "updated": updated}


def apply_forecast(plan):
	name = frappe.db.get_value("Production Forecast", {"year": YEAR, "month": MONTH}, "name")
	doc = frappe.get_doc("Production Forecast", name) if name else frappe.new_doc("Production Forecast")
	if not name:
		doc.update({"year": YEAR, "month": MONTH, "status": "Active", "remarks": REMARK})

	by_code = {row.item_code: row for row in doc.items}
	changed = not name
	for r in plan.rows:
		row = by_code.get(r.code)
		if not row:
			doc.append(
				"items", {"item_code": r.code, "forecast_qty": flt(r.forecast), "opening_qty": flt(r.opening)}
			)
			changed = True
		elif flt(row.forecast_qty) != flt(r.forecast) or flt(row.opening_qty) != flt(r.opening):
			row.forecast_qty, row.opening_qty = flt(r.forecast), flt(r.opening)
			changed = True
	if changed:
		doc.save()
	return {
		"name": doc.name,
		"action": "created" if not name else ("updated" if changed else "unchanged"),
		"rows": len(doc.items),
	}


def existing_entry(date, remark=REMARK):
	return frappe.db.get_value(
		"Daily Production Entry", {"posting_date": date, "remarks": remark, "docstatus": ("!=", 2)}, "name"
	)


def apply_entries(plan, remark=REMARK):
	created, skipped = [], []
	for date, lines in plan.entries.items():
		existing = existing_entry(date, remark)
		if existing:
			skipped.append(existing)
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Daily Production Entry",
				"posting_date": date,
				"remarks": remark,
				"items": [{"item_code": r.code, "qty": qty} for r, qty in lines],
			}
		)
		doc.insert()
		doc.submit()
		created.append(doc.name)
	return {"created": created, "skipped_existing": skipped}


# ---------------------------------------------------------------- replace_entries (0.1.10)


def forecast_differences(plan):
	"""Rows where Production Forecast PF-<year>-12 differs from the file ([] = identical)."""
	name = frappe.db.get_value("Production Forecast", {"year": YEAR, "month": MONTH}, "name")
	if not name:
		return ["no Production Forecast for the month"]
	stored = {
		r.item_code: r
		for r in frappe.get_all(
			"Production Forecast Item",
			filters={"parent": name, "parenttype": "Production Forecast"},
			fields=["item_code", "forecast_qty", "opening_qty"],
		)
	}
	diffs = [f"{code}: not in the file" for code in sorted(set(stored) - {r.code for r in plan.rows})]
	for r in plan.rows:
		row = stored.get(r.code)
		if not row:
			diffs.append(f"{r.code}: not in the forecast")
		elif flt(row.forecast_qty) != flt(r.forecast) or flt(row.opening_qty) != flt(r.opening):
			diffs.append(f"{r.code}: forecast {row.forecast_qty}/{flt(r.forecast)} opening {row.opening_qty}/{flt(r.opening)}")
	return diffs


def run_replace_entries(plan, dry_run, remark):
	print(
		f"\n=== {'DRY RUN' if dry_run else 'IMPORT'} (replace_entries): {len(plan.rows)} product rows, "
		f"sheet {SHEET}, remark {remark!r}"
	)
	problems = []
	if plan.to_create:
		problems.append(f"{len(plan.to_create)} Items missing: {[r.code for r in plan.to_create][:10]}")
	if plan.to_update:
		problems.append(f"{len(plan.to_update)} Items differ from the file: {[r.code for r in plan.to_update][:10]}")
	diffs = forecast_differences(plan)
	if diffs:
		problems.append(f"Production Forecast differs from the file ({len(diffs)}): {diffs[:10]}")
	blocking = frappe.get_all(
		"Daily Production Entry",
		filters={"posting_date": ("in", list(plan.entries)), "docstatus": ("<", 2)},
		fields=["name", "posting_date", "docstatus"],
		order_by="posting_date, name",
	)
	if blocking:
		problems.append(
			"entries already on these dates (cancel and delete them first): "
			+ ", ".join(f"{b.name} {b.posting_date} docstatus={b.docstatus}" for b in blocking)
		)

	print("Items and forecast: " + ("match the file" if not (plan.to_create or plan.to_update or diffs) else "DIFFER"))
	print("Daily Production Entries to create (one per date, submitted):")
	for date, lines in plan.entries.items():
		print(f"   {date}  rows={len(lines):3}  kg={sum(q * r.weight / 1000 for r, q in lines):12,.2f}")
	print(
		f"   total rows={sum(len(v) for v in plan.entries.values())}  "
		f"kg={sum(q * r.weight / 1000 for v in plan.entries.values() for r, q in v):,.2f}"
	)
	table("Skipped daily rows (item has no weight)", plan.skipped, lambda x: f"{x[0].code:9} {x[1]} qty={x[2]}")

	if problems:
		for problem in problems:
			print("   PROBLEM: " + problem)
		frappe.db.rollback()
		frappe.throw("Nothing written: " + "; ".join(problems))
	if dry_run:
		frappe.db.rollback()
		return "dry run: nothing written"

	frappe.flags.mute_messages = True
	try:
		result = apply_entries(plan, remark)
	finally:
		frappe.flags.mute_messages = False
	frappe.db.commit()
	print("\nRESULT:", frappe.as_json(result, indent=1))
	return result


# ---------------------------------------------------------------- verify

# First workbook (Daily_Production_Summary_Report.xlsx, output 1-4 Dec), kept for history.
TARGETS_V1 = {
	"Forecast kg total": 299964.50,
	"Forecast kg Process Meat": 237496.45,
	"Forecast kg Crumb": 62468.05,
	"Forecast Nos (Nos items)": 483666,
	"Output kg 2026-12-01": 7829.83,
	"Output kg 2026-12-02": 14147.18,
	"Output kg 2026-12-03": 11670.40,
	"Output kg 2026-12-04": 9831.06,
	"Output kg 1-4 Dec": 43478.47,
	"Output kg Process Meat": 35026.14,
	"Output kg Crumb": 8452.33,
	"Output Nos (Nos items)": 75016,
	"Achievement %": 14.49,
}

# Current workbook (Daily_Production_Summary_Report_2026-12-08.xlsx, output 1-8 Dec).
EXCEL_LAST_DAY = 8
DAY_KG = {1: 7829.83, 2: 14147.18, 3: 11670.40, 4: 12236.82, 5: 11722.30, 6: 9962.30, 7: 7420.55, 8: 9039.40}
DAY_ROWS = {1: 20, 2: 29, 3: 27, 4: 26, 5: 23, 6: 22, 7: 17, 8: 17}
TARGETS = {
	"Forecast kg total": 299964.50,
	"Forecast kg Process Meat": 237496.45,
	"Forecast kg Crumb": 62468.05,
	"Forecast Nos (Nos items)": 483666,
	**{f"Output kg 2026-12-{d:02d}": kg for d, kg in DAY_KG.items()},
	**{f"Rows 2026-12-{d:02d}": n for d, n in DAY_ROWS.items()},
	"Output kg 1-8 Dec": 84028.78,
	"Output kg Process Meat": 71581.69,
	"Output kg Crumb": 12447.09,
	"Output Nos (Nos items)": 147109,
	"Achievement %": 28.01,
}


def actual_sql():
	"""Control totals in plain SQL (submitted entries dated 1 .. EXCEL_LAST_DAY Dec)."""
	fc = frappe.db.sql(
		"""select i.section, i.uom, sum(i.forecast_qty) qty, sum(i.forecast_qty * i.weight_gms / 1000) kg
		from `tabProduction Forecast Item` i join `tabProduction Forecast` f on f.name = i.parent
		where i.parenttype = 'Production Forecast' and f.year = %s and f.month = %s
		group by i.section, i.uom""",
		(YEAR, MONTH),
		as_dict=True,
	)
	out = frappe.db.sql(
		"""select e.posting_date, i.section, i.uom, count(*) n, sum(i.qty) qty,
			sum(i.qty * i.weight_gms / 1000) kg, sum(i.qty_kg) stored_kg
		from `tabDaily Production Entry Item` i join `tabDaily Production Entry` e on e.name = i.parent
		where i.parenttype = 'Daily Production Entry' and e.docstatus = 1
			and e.posting_date between %s and %s
		group by e.posting_date, i.section, i.uom""",
		(datetime.date(YEAR, 12, 1), datetime.date(YEAR, 12, EXCEL_LAST_DAY)),
		as_dict=True,
	)

	def total(rows, field, **match):
		return sum(flt(r[field]) for r in rows if all(r[k] == v for k, v in match.items()))

	actual = {
		"Forecast kg total": total(fc, "kg"),
		"Forecast kg Process Meat": total(fc, "kg", section="Process Meat"),
		"Forecast kg Crumb": total(fc, "kg", section="Crumb"),
		"Forecast Nos (Nos items)": total(fc, "qty", uom="Nos"),
		"Output kg 1-8 Dec": total(out, "kg"),
		"Output kg Process Meat": total(out, "kg", section="Process Meat"),
		"Output kg Crumb": total(out, "kg", section="Crumb"),
		"Output Nos (Nos items)": total(out, "qty", uom="Nos"),
	}
	for d in range(1, EXCEL_LAST_DAY + 1):
		date = datetime.date(YEAR, 12, d)
		actual[f"Output kg {date}"] = total(out, "kg", posting_date=date)
		actual[f"Rows {date}"] = total(out, "n", posting_date=date)
	actual["Achievement %"] = (
		actual["Output kg 1-8 Dec"] / actual["Forecast kg total"] * 100 if actual["Forecast kg total"] else 0
	)
	stored_ok = abs(total(out, "stored_kg") - total(out, "kg")) < 1e-6
	return actual, stored_ok


def actual_report():
	"""The same totals read from the Daily Production Summary report (what users see)."""
	from slprod.sl_production.report.daily_production_summary.daily_production_summary import execute

	_columns, data, *_ = execute({"year": YEAR, "month": MONTH})
	grand = data[-1]
	sections = {r.get("section"): r for r in data if r.get("_row_type") == "section"}
	items = [r for r in data if r.get("_row_type") not in ("section", "total")]
	actual = {
		"Forecast kg total": flt(grand.get("forecast_kg")),
		"Forecast kg Process Meat": flt(sections.get("Process Meat", {}).get("forecast_kg")),
		"Forecast kg Crumb": flt(sections.get("Crumb", {}).get("forecast_kg")),
		"Forecast Nos (Nos items)": flt(grand.get("forecast_nos")),
		"Output kg 1-8 Dec": flt(grand.get("output_kg")),
		"Output kg Process Meat": flt(sections.get("Process Meat", {}).get("output_kg")),
		"Output kg Crumb": flt(sections.get("Crumb", {}).get("output_kg")),
		"Output Nos (Nos items)": flt(grand.get("output_nos")),
		"Achievement %": flt(grand.get("achievement_pct")),
	}
	for d in range(1, EXCEL_LAST_DAY + 1):
		date = datetime.date(YEAR, 12, d)
		actual[f"Output kg {date}"] = flt(grand.get(f"day_kg_{d}"))
		actual[f"Rows {date}"] = sum(1 for r in items if flt(r.get(f"day_kg_{d}")) or flt(r.get(f"day_{d}")))
	return actual


def verify():
	"""Expected (workbook) vs actual, from plain SQL and from the report. True if all match."""
	sql, stored_ok = actual_sql()
	try:
		report = actual_report()
	except Exception as e:
		report = {}
		print(f"   report could not be run: {e!r}")
	print(f"\n=== VERIFY ({frappe.local.site}) - expected vs actual, SQL and report (tolerance 0.01)")
	print(f"   {'':28} {'expected':>14}   {'SQL':>14}   {'report':>14}")
	ok_all = True
	for label, expected in TARGETS.items():
		values = [sql.get(label), report.get(label)]
		ok = all(v is not None and abs(round(v, 2) - expected) <= 0.01 for v in values)
		ok_all &= ok
		shown = ["—" if v is None else f"{v:14,.2f}" for v in values]
		print(f"   {label:28} {expected:14,.2f}   {shown[0]:>14}   {shown[1]:>14}   {'OK' if ok else 'MISMATCH'}")
	print(f"   stored kg columns agree with qty x weight: {stored_ok}")
	later = frappe.db.sql(
		"""select distinct posting_date from `tabDaily Production Entry`
		where docstatus = 1 and posting_date > %s and posting_date <= %s order by posting_date""",
		(datetime.date(YEAR, 12, EXCEL_LAST_DAY), datetime.date(YEAR, 12, 31)),
		pluck=True,
	)
	print(f"   submitted entries dated after {EXCEL_LAST_DAY} Dec (not in the workbook): {[str(d) for d in later]}")
	print(f"   Bins: {frappe.db.count('Bin')} | Stock Ledger Entries: {frappe.db.count('Stock Ledger Entry')}")
	print(f"ALL TARGETS {'MATCH' if ok_all else 'DO NOT MATCH'}")
	return ok_all
