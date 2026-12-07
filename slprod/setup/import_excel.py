# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""One-time, idempotent import of the Excel "Daily Production Summary Report", sheet 02.12.

bench --site <site> execute slprod.setup.import_excel.run \
	--kwargs "{'path': '/home/rajerp/cc-tmp/Daily_Production_Summary_Report.xlsx', 'dry_run': 1}"
bench --site <site> execute slprod.setup.import_excel.verify

Only cached cell values are read (data_only=True): the workbook has external links.
Creates/updates Items (production fields only), Production Forecast PF-2026-12 and one
submitted Daily Production Entry per day with output. No stock transactions are made.
"""

import datetime

import frappe
from frappe.utils import cstr, flt

SHEET = "02.12"
FIRST_ROW, LAST_ROW, HEADER_ROW = 4, 316, 3
YEAR, MONTH = 2026, "December"
REMARK = "Imported from Excel 02.12"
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


def run(path, sheet=SHEET, dry_run=1):
	dry_run = int(dry_run)
	frappe.only_for("System Manager")
	data = read_sheet(path, sheet)
	plan = build_plan(data)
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


def existing_entry(date):
	return frappe.db.get_value(
		"Daily Production Entry", {"posting_date": date, "remarks": REMARK, "docstatus": ("!=", 2)}, "name"
	)


def apply_entries(plan):
	created, skipped = [], []
	for date, lines in plan.entries.items():
		existing = existing_entry(date)
		if existing:
			skipped.append(existing)
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Daily Production Entry",
				"posting_date": date,
				"remarks": REMARK,
				"items": [{"item_code": r.code, "qty": qty} for r, qty in lines],
			}
		)
		doc.insert()
		doc.submit()
		created.append(doc.name)
	return {"created": created, "skipped_existing": skipped}


# ---------------------------------------------------------------- verify (plain SQL)

TARGETS = {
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


def verify():
	fc = frappe.db.sql(
		"""select i.section, i.uom, sum(i.forecast_qty) qty, sum(i.forecast_qty * i.weight_gms / 1000) kg,
			sum(i.forecast_kg) stored_kg
		from `tabProduction Forecast Item` i join `tabProduction Forecast` f on f.name = i.parent
		where i.parenttype = 'Production Forecast' and f.year = %s and f.month = %s
		group by i.section, i.uom""",
		(YEAR, MONTH),
		as_dict=True,
	)
	out = frappe.db.sql(
		"""select e.posting_date, i.section, i.uom, sum(i.qty) qty, sum(i.qty * i.weight_gms / 1000) kg,
			sum(i.qty_kg) stored_kg
		from `tabDaily Production Entry Item` i join `tabDaily Production Entry` e on e.name = i.parent
		where i.parenttype = 'Daily Production Entry' and e.docstatus = 1
			and e.posting_date between %s and %s
		group by e.posting_date, i.section, i.uom""",
		(f"{YEAR}-12-01", f"{YEAR}-12-31"),
		as_dict=True,
	)

	def total(rows, field, **match):
		return sum(flt(r[field]) for r in rows if all(r[k] == v for k, v in match.items()))

	# the Excel covers 1-4 Dec: output targets count only those days (later entries are real data)
	excel_days = {datetime.date(YEAR, 12, d) for d in range(1, 5)}
	out_excel = [r for r in out if r.posting_date in excel_days]

	actual = {
		"Forecast kg total": total(fc, "kg"),
		"Forecast kg Process Meat": total(fc, "kg", section="Process Meat"),
		"Forecast kg Crumb": total(fc, "kg", section="Crumb"),
		"Forecast Nos (Nos items)": total(fc, "qty", uom="Nos"),
		"Output kg 1-4 Dec": total(out_excel, "kg"),
		"Output kg Process Meat": total(out_excel, "kg", section="Process Meat"),
		"Output kg Crumb": total(out_excel, "kg", section="Crumb"),
		"Output Nos (Nos items)": total(out_excel, "qty", uom="Nos"),
	}
	for day in range(1, 5):
		date = datetime.date(YEAR, 12, day)
		actual[f"Output kg {date}"] = total(out_excel, "kg", posting_date=date)
	actual["Achievement %"] = (
		actual["Output kg 1-4 Dec"] / actual["Forecast kg total"] * 100 if actual["Forecast kg total"] else 0
	)

	print(f"\n=== VERIFY ({frappe.local.site}) - expected vs actual (tolerance 0.01)")
	ok_all = True
	for label, expected in TARGETS.items():
		value = actual[label]
		ok = abs(round(value, 2) - expected) <= 0.01
		ok_all &= ok
		print(
			f"   {label:28} expected {expected:14,.2f}   actual {value:14,.4f}   {'OK' if ok else 'MISMATCH'}"
		)
	print(
		f"   stored kg columns agree with qty x weight: forecast {abs(total(fc, 'stored_kg') - total(fc, 'kg')) < 1e-6}, "
		f"output {abs(total(out, 'stored_kg') - total(out, 'kg')) < 1e-6}"
	)
	print(
		f"   other submitted entries dated outside 1-4 Dec: {sorted({str(r.posting_date) for r in out} - {f'{YEAR}-12-0{d}' for d in range(1, 5)})}"
	)
	print(
		f"   Bins: {frappe.db.count('Bin')} | Stock Ledger Entries: {frappe.db.count('Stock Ledger Entry')}"
	)
	print(f"ALL TARGETS {'MATCH' if ok_all else 'DO NOT MATCH'}")
	return ok_all
