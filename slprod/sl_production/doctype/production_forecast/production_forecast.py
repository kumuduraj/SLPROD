# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

import calendar
import datetime

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, flt

from slprod.production import (
	MONTHS,
	UOM_NOS,
	check_any_permission,
	check_duplicate_items,
	get_item_map,
	get_ordered_production_items,
	kg,
	refresh_item_details,
	row_values,
)

DOCTYPE = "Production Forecast"


class ProductionForecast(Document):
	def before_insert(self):
		self.set_period()

	def validate(self):
		self.set_period()
		self.validate_unique_period()
		check_duplicate_items(self)
		refresh_item_details(self)
		self.calculate()

	def set_period(self):
		year = cint(self.year)
		if not (2000 <= year <= 2100):
			frappe.throw(_("Year must be between 2000 and 2100."))
		if self.month not in MONTHS:
			frappe.throw(_("Select a valid month."))
		month = MONTHS.index(self.month) + 1
		self.month_no = f"{month:02d}"
		self.from_date = datetime.date(year, month, 1)
		self.to_date = datetime.date(year, month, calendar.monthrange(year, month)[1])

	def validate_unique_period(self):
		existing = frappe.db.get_value(DOCTYPE, {"year": self.year, "month": self.month}, "name")
		is_new = self.is_new() or self.flags.in_insert
		if existing and (is_new or existing != self.name):
			frappe.throw(
				_("A Production Forecast for {0} {1} already exists: {2}").format(
					self.month, self.year, frappe.bold(existing)
				),
				title=_("Duplicate forecast"),
			)

	def calculate(self):
		total_nos = total_kg = total_opening_kg = 0.0
		for row in self.items:
			row.forecast_kg = kg(row.forecast_qty, row.weight_gms)
			row.opening_kg = kg(row.opening_qty, row.weight_gms)
			if row.uom == UOM_NOS:
				total_nos += flt(row.forecast_qty)
			total_kg += row.forecast_kg
			total_opening_kg += row.opening_kg
		self.total_forecast_nos = total_nos
		self.total_forecast_kg = total_kg
		self.total_opening_kg = total_opening_kg


def get_forecast_name(year, month):
	return frappe.db.get_value(DOCTYPE, {"year": cint(year), "month": month}, "name")


def previous_period(year, month):
	month_index = MONTHS.index(month)
	if month_index == 0:
		return cint(year) - 1, MONTHS[11]
	return cint(year), MONTHS[month_index - 1]


@frappe.whitelist()
def get_production_items(existing=None):
	"""Rows for every enabled production item not already in the table."""
	check_any_permission(DOCTYPE)
	existing = set(frappe.parse_json(existing) or [])
	return [row_values(item) for item in get_ordered_production_items() if item.name not in existing]


@frappe.whitelist()
def copy_from_previous_month(year, month):
	"""Items + forecast_qty of the previous month's forecast (opening left 0)."""
	check_any_permission(DOCTYPE)
	prev_year, prev_month = previous_period(year, month)
	source = get_forecast_name(prev_year, prev_month)
	if not source:
		frappe.throw(_("No Production Forecast found for {0} {1}.").format(prev_month, prev_year))

	source_rows = frappe.get_all(
		"Production Forecast Item",
		filters={"parent": source, "parenttype": DOCTYPE},
		fields=["item_code", "forecast_qty"],
		order_by="idx",
	)
	items = get_item_map(r.item_code for r in source_rows)
	rows, skipped = [], []
	for r in source_rows:
		item = items.get(r.item_code)
		if not item or not item.custom_is_production_item:
			skipped.append(r.item_code)
			continue
		rows.append({**row_values(item), "forecast_qty": flt(r.forecast_qty), "opening_qty": 0})
	return {"source": source, "rows": rows, "skipped": skipped}


@frappe.whitelist()
def upload_forecast(file_url):
	"""Parse an .xlsx/.csv with columns item_code, forecast_qty[, opening_qty].

	Returns the parsed rows (with item details) for the form to merge, plus the codes that
	are not production items. The form updates matching rows and appends missing ones."""
	check_any_permission(DOCTYPE)
	table = read_upload(file_url)

	header_index, columns = find_header(table)
	parsed = {}
	for raw in table[header_index + 1 :]:
		code = cstr(cell(raw, columns["item_code"])).strip()
		if not code:
			continue
		row = {"forecast_qty": flt(cell(raw, columns["forecast_qty"]))}
		if "opening_qty" in columns:
			row["opening_qty"] = flt(cell(raw, columns["opening_qty"]))
		parsed[code] = row  # last occurrence wins

	items = get_item_map(parsed)
	rows, unmatched = [], []
	for code, values in parsed.items():
		item = items.get(code)
		if not item or not item.custom_is_production_item:
			unmatched.append(code)
			continue
		rows.append({**row_values(item), **values})
	return {
		"rows": rows,
		"unmatched": unmatched,
		"has_opening": "opening_qty" in columns,
	}


def cell(row, index):
	return row[index] if index < len(row) else None


def read_upload(file_url):
	from frappe.utils.csvutils import read_csv_content
	from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

	file_name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not file_name:
		frappe.throw(_("File not found."))
	file_doc = frappe.get_doc("File", file_name)
	if not frappe.has_permission("File", "read", doc=file_doc):
		frappe.throw(_("Not permitted"), frappe.PermissionError)

	extension = (file_doc.file_name or file_url).rsplit(".", 1)[-1].lower()
	if extension == "xlsx":
		return read_xlsx_file_from_attached_file(fcontent=file_doc.get_content(), read_only=True) or []
	if extension == "csv":
		return read_csv_content(file_doc.get_content()) or []
	frappe.throw(_("Upload an .xlsx or .csv file."))


def find_header(table):
	for index, raw in enumerate(table[:20]):
		names = [cstr(v).strip().lower() for v in raw]
		if "item_code" in names and "forecast_qty" in names:
			columns = {"item_code": names.index("item_code"), "forecast_qty": names.index("forecast_qty")}
			if "opening_qty" in names:
				columns["opening_qty"] = names.index("opening_qty")
			return index, columns
	frappe.throw(_("Header row with columns item_code and forecast_qty not found."))
