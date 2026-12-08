# Copyright (c) 2026, Evonet and contributors
# For license information, please see license.txt

"""SL Production tests.

Run ONLY on the test site (allow_tests is off on production):
	bench --site slprodtest.local run-tests --app slprod

Every record these tests create is prefixed (Items "SLPT-", users "slpt-...@gills.test",
remarks "SLPT test") and uses periods no real data uses (entries in 2001, forecast naming in
2099). The imported GFxxxx data is never read for assertions or modified. Everything is rolled
back by IntegrationTestCase and removed again in tearDownClass as a safety net.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from slprod.api.item import get_item_details, item_query
from slprod.api.production import get_summary
from slprod.production import kg

REMARK = "SLPT test"
USER_PU = "slpt-pu@gills.test"
USER_NONE = "slpt-norole@gills.test"
FIX_YEAR = 2001  # March = mixed fixture, April = no forecast, May = snapshot
PF_YEAR = 2099  # forecast naming tests

ITEMS = {
	# code: (stock_uom, weight_gms, section, category, is_production_item)
	"SLPT-NOS-250": ("Nos", 250, "Process Meat", "A", 1),
	"SLPT-NOS-500": ("Nos", 500, "Process Meat", "C", 1),
	"SLPT-KG-1000": ("Kg", 1000, "Crumb", "B", 1),
	"SLPT-KG-NOFC": ("Kg", 1000, "Crumb", "B", 1),
	"SLPT-ZERO": ("Nos", 0, "Crumb", "D", 1),
	"SLPT-SNAP": ("Nos", 200, "Crumb", "A", 1),
	"SLPT-NONPROD": ("Nos", 100, "", "", 0),
}


def cleanup():
	"""Remove anything these tests could have left behind (SQL level, test records only)."""
	dpes = frappe.get_all("Daily Production Entry", {"remarks": REMARK}, pluck="name")
	pfs = frappe.get_all("Production Forecast", {"remarks": REMARK}, pluck="name")
	for parenttype, child, names in (
		("Daily Production Entry", "Daily Production Entry Item", dpes),
		("Production Forecast", "Production Forecast Item", pfs),
	):
		if names:
			frappe.db.delete(child, {"parent": ("in", names), "parenttype": parenttype})
			frappe.db.delete(parenttype, {"name": ("in", names)})
			frappe.db.delete("Version", {"ref_doctype": parenttype, "docname": ("in", names)})

	for df in frappe.get_meta("Item").get_table_fields():
		frappe.db.delete(df.options, {"parenttype": "Item", "parent": ("like", "SLPT-%")})
	frappe.db.delete("Item", {"name": ("like", "SLPT-%")})
	frappe.db.delete("Version", {"ref_doctype": "Item", "docname": ("like", "SLPT-%")})

	users = [USER_PU, USER_NONE]
	frappe.db.delete("Has Role", {"parent": ("in", users)})
	frappe.db.delete("User", {"name": ("in", users)})
	contacts = frappe.get_all("Contact", {"email_id": ("in", users)}, pluck="name")
	if contacts:
		for df in frappe.get_meta("Contact").get_table_fields():
			frappe.db.delete(df.options, {"parenttype": "Contact", "parent": ("in", contacts)})
		frappe.db.delete("Contact", {"name": ("in", contacts)})
	frappe.db.commit()


def make_item(code):
	uom, weight, section, category, is_prod = ITEMS[code]
	return frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": f"{code} test item",
			"item_group": "Products",
			"stock_uom": uom,
			"is_stock_item": 0,
			"custom_is_production_item": is_prod,
			"custom_production_section": section,
			"custom_production_category": category,
			"custom_weight_gms": weight,
		}
	).insert(ignore_permissions=True)


def make_user(email, roles):
	return frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "SLPT",
			"send_welcome_email": 0,
			"user_type": "System User",
			"roles": [{"role": r} for r in roles],
		}
	).insert(ignore_permissions=True)


def dpe(posting_date, rows, submit=False, save=True):
	doc = frappe.get_doc(
		{
			"doctype": "Daily Production Entry",
			"posting_date": posting_date,
			"remarks": REMARK,
			"items": [{"item_code": code, "qty": qty} for code, qty in rows],
		}
	)
	if save:
		doc.insert(ignore_permissions=True)
		if submit:
			doc.submit()
	return doc


def forecast(year, month, rows, insert=True):
	doc = frappe.get_doc(
		{
			"doctype": "Production Forecast",
			"year": year,
			"month": month,
			"remarks": REMARK,
			"items": [{"item_code": code, "forecast_qty": qty} for code, qty in rows],
		}
	)
	if insert:
		doc.insert(ignore_permissions=True)
	return doc


class TestSLProduction(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cleanup()
		# Guard: the periods used here must be empty on this site.
		for doctype, field in (("Daily Production Entry", "posting_date"),):
			used = frappe.db.count(doctype, {field: ("between", (f"{FIX_YEAR}-01-01", f"{FIX_YEAR}-12-31"))})
			assert not used, f"{doctype} already has records in {FIX_YEAR}; refusing to run"
		for year in (FIX_YEAR, PF_YEAR):
			assert not frappe.db.count("Production Forecast", {"year": year}), (
				f"Production Forecast already exists for {year}; refusing to run"
			)
		for code in ITEMS:
			make_item(code)
		make_user(USER_PU, ["Production User"])
		make_user(USER_NONE, [])

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		cleanup()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	# ------------------------------------------------------------------ kg conversion

	def test_01_kg_conversion(self):
		self.assertEqual(kg(4, 250), 1.0)
		self.assertEqual(kg(3, 1000), 3.0)
		self.assertEqual(kg(0, 250), 0.0)

		doc = dpe(f"{FIX_YEAR}-06-01", [("SLPT-NOS-250", 4), ("SLPT-KG-1000", 3)])
		rows = {r.item_code: r for r in doc.items}
		self.assertAlmostEqual(rows["SLPT-NOS-250"].qty_kg, 1.0)
		self.assertAlmostEqual(rows["SLPT-KG-1000"].qty_kg, 3.0)
		self.assertEqual(doc.total_qty_nos, 4)
		self.assertEqual(doc.total_qty_kg_uom, 3)
		self.assertAlmostEqual(doc.total_kg, 4.0)

		# Item hook: Nos item gets 1 Kg = 1000 / 250 = 4 Nos
		uoms = {u.uom: u.conversion_factor for u in frappe.get_doc("Item", "SLPT-NOS-250").uoms}
		self.assertAlmostEqual(uoms.get("Kg"), 4.0)

	# ------------------------------------------------------------------ duplicate rows

	def test_02_duplicate_rows(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Each item may appear only once"):
			dpe(f"{FIX_YEAR}-06-02", [("SLPT-NOS-250", 1), ("SLPT-KG-1000", 1), ("SLPT-NOS-250", 2)])
		with self.assertRaisesRegex(frappe.ValidationError, "Each item may appear only once"):
			forecast(PF_YEAR, "February", [("SLPT-NOS-250", 1), ("SLPT-NOS-250", 2)])

	# ------------------------------------------------------------------ future date

	def test_03_future_date_rejected(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Posting Date cannot be in the future"):
			dpe(add_days(nowdate(), 1), [("SLPT-NOS-250", 1)])
		# today is allowed
		self.assertTrue(dpe(nowdate(), [("SLPT-NOS-250", 1)]).name)

	# ------------------------------------------------------------------ zero weight

	def test_04_zero_weight(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Set Weight \\(GMS\\) on Item"):
			dpe(f"{FIX_YEAR}-06-03", [("SLPT-ZERO", 5)])
		# a zero-qty row for the same item is simply dropped, not an error
		doc = dpe(f"{FIX_YEAR}-06-03", [("SLPT-ZERO", 0), ("SLPT-NOS-250", 4)])
		self.assertEqual([r.item_code for r in doc.items], ["SLPT-NOS-250"])
		self.assertEqual(doc.items[0].idx, 1)
		# the Item itself saves with weight 0 (warning only) and gets no Kg UOM row
		self.assertNotIn("Kg", [u.uom for u in frappe.get_doc("Item", "SLPT-ZERO").uoms])

	# ------------------------------------------------------------------ forecast naming / uniqueness

	def test_05_forecast_name_padding_and_uniqueness(self):
		jan = forecast(PF_YEAR, "January", [("SLPT-NOS-250", 400)])
		self.assertEqual(jan.name, f"PF-{PF_YEAR}-01")
		self.assertEqual(jan.month_no, "01")
		self.assertEqual(str(jan.from_date), f"{PF_YEAR}-01-01")
		self.assertEqual(str(jan.to_date), f"{PF_YEAR}-01-31")

		october = forecast(PF_YEAR, "October", [("SLPT-NOS-250", 1)])
		self.assertEqual(october.name, f"PF-{PF_YEAR}-10")

		with self.assertRaisesRegex(frappe.ValidationError, "already exists"):
			forecast(PF_YEAR, "January", [("SLPT-KG-1000", 1)])

		# re-saving the existing forecast is not a duplicate
		jan.reload()
		jan.items[0].forecast_qty = 800
		jan.save(ignore_permissions=True)
		self.assertAlmostEqual(jan.total_forecast_kg, 200.0)

	# ------------------------------------------------------------------ weight snapshot

	def test_06_weight_snapshot_on_resave(self):
		doc = dpe(f"{FIX_YEAR}-05-10", [("SLPT-SNAP", 10)])
		self.assertEqual(doc.items[0].weight_gms, 200)
		self.assertAlmostEqual(doc.items[0].qty_kg, 2.0)

		frappe.db.set_value("Item", "SLPT-SNAP", "custom_weight_gms", 400)

		doc.reload()
		doc.items[0].qty = 20
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.items[0].weight_gms, 200, "existing row must keep its weight snapshot")
		self.assertAlmostEqual(doc.items[0].qty_kg, 4.0)

		# a new entry snapshots the new weight
		new = dpe(f"{FIX_YEAR}-05-11", [("SLPT-SNAP", 10)])
		self.assertEqual(new.items[0].weight_gms, 400)
		self.assertAlmostEqual(new.items[0].qty_kg, 4.0)

		# changing a row's item re-pulls that row's details from Item
		doc.reload()
		doc.items[0].item_code = "SLPT-NOS-500"
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.items[0].weight_gms, 500)
		self.assertEqual(doc.items[0].section, "Process Meat")
		self.assertAlmostEqual(doc.items[0].qty_kg, 10.0)

	def test_07_snapshot_overrides_client_values_on_new_rows(self):
		doc = dpe(f"{FIX_YEAR}-05-12", [("SLPT-NOS-250", 4)], save=False)
		doc.items[0].weight_gms = 9999
		doc.items[0].section = "Crumb"
		doc.insert(ignore_permissions=True)
		self.assertEqual(doc.items[0].weight_gms, 250)
		self.assertEqual(doc.items[0].section, "Process Meat")

	# ------------------------------------------------------------------ item API gate / non-production

	def test_08_item_api_permission_gate(self):
		frappe.set_user(USER_NONE)
		with self.assertRaises(frappe.PermissionError):
			item_query("Item", "SLPT", "name", 0, 20, {})
		with self.assertRaises(frappe.PermissionError):
			get_item_details("SLPT-NOS-250")

		frappe.set_user(USER_PU)
		codes = [r[0] for r in item_query("Item", "SLPT", "name", 0, 50, {})]
		self.assertIn("SLPT-NOS-250", codes)
		self.assertIn("SLPT-KG-1000", codes)
		details = get_item_details("SLPT-NOS-250")
		self.assertEqual(details["custom_weight_gms"], 250)
		self.assertEqual(details["stock_uom"], "Nos")
		self.assertEqual(
			set(details),
			{
				"item_code",
				"item_name",
				"custom_production_section",
				"custom_production_category",
				"stock_uom",
				"custom_weight_gms",
			},
		)
		# section filter + page_len cap
		crumb = [r[0] for r in item_query("Item", "SLPT", "name", 0, 500, {"section": "Crumb"})]
		self.assertNotIn("SLPT-NOS-250", crumb)
		self.assertIn("SLPT-KG-1000", crumb)
		self.assertLessEqual(len(item_query("Item", "", "name", 0, 500, {})), 50)

	def test_09_non_production_item_rejected(self):
		frappe.set_user(USER_PU)
		self.assertNotIn("SLPT-NONPROD", [r[0] for r in item_query("Item", "SLPT", "name", 0, 50, {})])
		with self.assertRaisesRegex(frappe.ValidationError, "is not a production item"):
			get_item_details("SLPT-NONPROD")
		frappe.set_user("Administrator")
		with self.assertRaisesRegex(frappe.ValidationError, "is not a production item"):
			dpe(f"{FIX_YEAR}-06-04", [("SLPT-NONPROD", 1)])
		with self.assertRaisesRegex(frappe.ValidationError, "is not a production item"):
			forecast(PF_YEAR, "March", [("SLPT-NONPROD", 1)])

	# ------------------------------------------------------------------ get_summary

	def test_10_summary_mixed_uom_and_docstatus(self):
		forecast(
			FIX_YEAR,
			"March",
			[("SLPT-NOS-250", 400), ("SLPT-KG-1000", 50), ("SLPT-NOS-500", 100)],
		)  # forecast kg: 100 + 50 + 50 = 200
		dpe(
			f"{FIX_YEAR}-03-02", [("SLPT-NOS-250", 40), ("SLPT-KG-1000", 5), ("SLPT-KG-NOFC", 2)], submit=True
		)
		dpe(f"{FIX_YEAR}-03-03", [("SLPT-NOS-250", 20)], submit=True)
		dpe(f"{FIX_YEAR}-03-03", [("SLPT-NOS-500", 100)])  # draft -> excluded
		cancelled = dpe(f"{FIX_YEAR}-03-04", [("SLPT-KG-1000", 30)], submit=True)
		cancelled.cancel()  # cancelled -> excluded

		s = get_summary(FIX_YEAR, "March")
		self.assertEqual(s["no_forecast"], 0)
		self.assertEqual(
			[r["item_code"] for r in s["rows"]],
			["SLPT-NOS-250", "SLPT-KG-1000", "SLPT-NOS-500", "SLPT-KG-NOFC"],
			"forecast order first, then non-forecast items",
		)
		rows = {r["item_code"]: r for r in s["rows"]}
		self.assertAlmostEqual(rows["SLPT-NOS-250"]["output_qty"], 60)
		self.assertAlmostEqual(rows["SLPT-NOS-250"]["output_kg"], 15.0)
		self.assertAlmostEqual(rows["SLPT-NOS-250"]["balance_kg"], 85.0)
		self.assertAlmostEqual(rows["SLPT-NOS-250"]["achievement_pct"], 15.0)
		self.assertEqual(rows["SLPT-NOS-250"]["day_2"], 40)
		self.assertIsNone(rows["SLPT-NOS-250"]["day_4"])
		self.assertEqual(rows["SLPT-NOS-500"]["output_qty"], 0, "draft entry must not count")
		self.assertIsNone(rows["SLPT-NOS-500"]["day_3"])
		self.assertEqual(rows["SLPT-KG-1000"]["output_qty"], 5, "cancelled entry must not count")
		self.assertEqual(rows["SLPT-KG-NOFC"]["no_forecast"], 1)

		t = s["totals"]
		self.assertAlmostEqual(t["forecast_kg"], 200.0)
		self.assertAlmostEqual(t["output_kg"], 22.0)  # 10 + 5 + 2 + 5
		self.assertAlmostEqual(t["balance_kg"], 178.0)
		self.assertAlmostEqual(t["achievement_pct"], 11.0)
		# Nos and Kg-UOM quantities are never added together
		self.assertAlmostEqual(t["forecast_nos"], 500)
		self.assertAlmostEqual(t["output_nos"], 60)
		self.assertAlmostEqual(t["forecast_kg_uom"], 50)
		self.assertAlmostEqual(t["output_kg_uom"], 7)
		self.assertAlmostEqual(t["day_kg"][2], 17.0)
		self.assertAlmostEqual(t["day_kg"][3], 5.0)
		self.assertAlmostEqual(t["day_kg"][4], 0.0)

		sections = {x["section"]: x for x in s["sections"]}
		self.assertEqual([x["section"] for x in s["sections"]], ["Process Meat", "Crumb"])
		self.assertAlmostEqual(sections["Process Meat"]["forecast_kg"], 150.0)
		self.assertAlmostEqual(sections["Process Meat"]["output_kg"], 15.0)
		self.assertAlmostEqual(sections["Crumb"]["output_kg"], 7.0)

		filtered = get_summary(FIX_YEAR, "March", section="Crumb")
		self.assertAlmostEqual(filtered["totals"]["output_kg"], 7.0)
		self.assertEqual(get_summary(FIX_YEAR, 3)["totals"]["output_kg"], t["output_kg"])

	def test_13_already_entered_guard(self):
		from slprod.sl_production.doctype.daily_production_entry.daily_production_entry import (
			get_already_entered,
		)

		day = f"{FIX_YEAR}-06-10"
		first = dpe(day, [("SLPT-NOS-250", 10), ("SLPT-KG-1000", 2)], submit=True)
		dpe(day, [("SLPT-NOS-500", 3)])  # draft: never counts

		# same item, same date, no tick -> refused, message names the other entry and its qty
		second = dpe(day, [("SLPT-NOS-250", 5)], save=False)
		second.section = "Crumb"  # Section does not change the rule
		with self.assertRaises(frappe.ValidationError) as ctx:
			second.insert(ignore_permissions=True)
		self.assertIn(first.name, str(ctx.exception))
		self.assertIn("10", str(ctx.exception))

		# genuine second batch: ticked -> saved and submitted, both count in the summary
		second.confirm_additional_production = 1
		second.insert(ignore_permissions=True)
		second.submit()
		self.assertEqual(
			get_summary(FIX_YEAR, "June", item_code="SLPT-NOS-250")["rows"][0]["day_10"], 15
		)

		# a third entry sees both submitted entries
		found = get_already_entered(day, ["SLPT-NOS-250", "SLPT-NOS-500"])
		self.assertEqual(sorted(e["entry"] for e in found["items"]["SLPT-NOS-250"]), sorted([first.name, second.name]))
		self.assertNotIn("SLPT-NOS-500", found["items"], "draft entries do not count")

		# other date, other item, draft and cancelled entries: no tick needed
		dpe(f"{FIX_YEAR}-06-11", [("SLPT-NOS-250", 1)], submit=True)
		dpe(day, [("SLPT-NOS-500", 1)], submit=True)
		first.cancel()
		dpe(day, [("SLPT-KG-1000", 4)], submit=True)  # only `first` (now cancelled) had it

		# amending a cancelled entry does not see itself; the tick is not copied
		second.cancel()
		amended = frappe.copy_doc(second, ignore_no_copy=False)  # as the form's Amend does
		amended.docstatus = 0
		amended.amended_from = second.name
		self.assertFalse(amended.confirm_additional_production, "no_copy: the tick is not carried over")
		amended.insert(ignore_permissions=True)  # first + second cancelled: nothing left to clash

	def test_11_summary_no_forecast_month(self):
		dpe(f"{FIX_YEAR}-04-05", [("SLPT-NOS-250", 8)], submit=True)
		s = get_summary(FIX_YEAR, "April")
		self.assertEqual(s["no_forecast"], 1)
		self.assertIsNone(s["forecast"])
		self.assertIsNone(s["totals"]["achievement_pct"])
		self.assertIsNone(s["kpis"]["achievement_pct"])
		self.assertIsNone(s["kpis"]["forecast_kg"])
		self.assertIsNone(s["kpis"]["run_rate_kg"])
		self.assertIsNone(s["sections"][0]["achievement_pct"])
		self.assertAlmostEqual(s["totals"]["output_kg"], 2.0)
		self.assertEqual([r["no_forecast"] for r in s["rows"]], [1])

	def test_12_summary_requires_read_access(self):
		frappe.set_user(USER_NONE)
		with self.assertRaises(frappe.PermissionError):
			get_summary(FIX_YEAR, "March")
		frappe.set_user(USER_PU)
		self.assertIn("rows", get_summary(FIX_YEAR, "April"))
