// Copyright (c) 2026, Evonet and contributors
// For license information, please see license.txt

const PF_METHOD = "slprod.sl_production.doctype.production_forecast.production_forecast";
const PF_ROW_DT = "Production Forecast Item";
const PF_DETAIL_MAP = {
	item_name: "item_name",
	section: "custom_production_section",
	category: "custom_production_category",
	uom: "stock_uom",
	weight_gms: "custom_weight_gms",
};

frappe.ui.form.on("Production Forecast", {
	setup(frm) {
		frm.set_query("item_code", "items", () => ({ query: "slprod.api.item.item_query" }));
	},

	onload(frm) {
		slprod_full_width(frm);
	},

	refresh(frm) {
		slprod_full_width(frm);
		const grid = frm.fields_dict.items.grid;
		if (!frm.perm[0]?.write) {
			grid.clear_custom_buttons();
			return;
		}
		// opened from the dashboard's Edit Forecast with no forecast for the month: pre-run Get Production Items
		if (frm.is_new() && frappe.flags.slprod_prefill_forecast) {
			frappe.flags.slprod_prefill_forecast = false;
			if (!(frm.doc.items || []).length) pf_get_production_items(frm);
		}
		// top-level buttons (not grouped), plus Get Production Items under the Items grid
		frm.add_custom_button(__("Get Production Items"), () => pf_get_production_items(frm));
		frm.add_custom_button(__("Upload Forecast"), () => pf_upload_forecast(frm));
		frm.add_custom_button(__("Copy from Previous Month"), () => pf_copy_previous(frm));
		grid.add_custom_button(__("Get Production Items"), () => pf_get_production_items(frm));
	},

	items_remove(frm) {
		pf_calculate_totals(frm);
	},
});

frappe.ui.form.on(PF_ROW_DT, {
	item_code(frm, cdt, cdn) {
		pf_fill_row(frm, cdt, cdn);
	},
	forecast_qty(frm, cdt, cdn) {
		pf_calculate_row(frm, cdt, cdn);
	},
	opening_qty(frm, cdt, cdn) {
		pf_calculate_row(frm, cdt, cdn);
	},
});

function pf_kg(qty, weight) {
	return (flt(qty) * flt(weight)) / 1000;
}

function pf_fill_row(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row.item_code) return;
	frappe
		.call({ method: "slprod.api.item.get_item_details", args: { item_code: row.item_code } })
		.then((r) => {
			const values = {};
			for (const [field, source] of Object.entries(PF_DETAIL_MAP)) {
				values[field] = r.message[source] ?? "";
			}
			return frappe.model.set_value(cdt, cdn, values);
		})
		.then(() => pf_calculate_row(frm, cdt, cdn));
}

function pf_calculate_row(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	row.forecast_kg = pf_kg(row.forecast_qty, row.weight_gms);
	row.opening_kg = pf_kg(row.opening_qty, row.weight_gms);
	frm.refresh_field("items");
	pf_calculate_totals(frm);
}

function pf_calculate_totals(frm) {
	let nos = 0;
	let forecast_kg = 0;
	let opening_kg = 0;
	(frm.doc.items || []).forEach((row) => {
		if (row.uom === "Nos") nos += flt(row.forecast_qty);
		forecast_kg += pf_kg(row.forecast_qty, row.weight_gms);
		opening_kg += pf_kg(row.opening_qty, row.weight_gms);
	});
	frm.set_value({
		total_forecast_nos: nos,
		total_forecast_kg: forecast_kg,
		total_opening_kg: opening_kg,
	});
}

function pf_add_rows(frm, rows) {
	rows.forEach((values) => {
		const row = frm.add_child("items", values);
		row.forecast_kg = pf_kg(row.forecast_qty, row.weight_gms);
		row.opening_kg = pf_kg(row.opening_qty, row.weight_gms);
	});
	frm.refresh_field("items");
	pf_calculate_totals(frm);
}

// Resolve once Year and Month are set, asking for them first on a doc that has none.
function pf_ensure_period(frm) {
	if (frm.doc.year && frm.doc.month) return Promise.resolve();
	const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());
	const month_df = frappe.meta.get_docfield(frm.doctype, "month");
	const months = (month_df.options || "").split("\n").filter(Boolean);
	return new Promise((resolve) => {
		frappe.prompt(
			[
				{
					fieldname: "year",
					fieldtype: "Int",
					label: __("Year"),
					reqd: 1,
					default: frm.doc.year || today.getFullYear(),
				},
				{
					fieldname: "month",
					fieldtype: "Select",
					label: __("Month"),
					options: months,
					reqd: 1,
					default: frm.doc.month || months[today.getMonth()],
				},
			],
			(values) => frm.set_value({ year: values.year, month: values.month }).then(resolve),
			__("Forecast Period"),
			__("Continue")
		);
	});
}

function pf_get_production_items(frm) {
	pf_ensure_period(frm).then(() => pf_fetch_production_items(frm));
}

function pf_fetch_production_items(frm) {
	const existing = (frm.doc.items || []).map((row) => row.item_code).filter(Boolean);
	frappe
		.call({ method: `${PF_METHOD}.get_production_items`, args: { existing }, freeze: true })
		.then((r) => {
			pf_add_rows(frm, r.message || []);
			frappe.show_alert({
				message: __("{0} production items added", [(r.message || []).length]),
				indicator: "green",
			});
		});
}

function pf_copy_previous(frm) {
	pf_ensure_period(frm).then(() => pf_copy_previous_month(frm));
}

function pf_copy_previous_month(frm) {
	const run = () =>
		frappe
			.call({
				method: `${PF_METHOD}.copy_from_previous_month`,
				args: { year: frm.doc.year, month: frm.doc.month },
				freeze: true,
			})
			.then((r) => {
				const { source, rows, skipped } = r.message;
				frm.clear_table("items");
				pf_add_rows(frm, rows);
				let msg = __("Copied {0} items from {1}. Opening left at 0.", [rows.length, source]);
				if (skipped.length) {
					msg += "<br>" + __("Skipped (no longer production items): {0}", [skipped.join(", ")]);
				}
				frappe.msgprint(msg);
			});
	if ((frm.doc.items || []).length) {
		frappe.confirm(__("Replace all current rows with the previous month's forecast?"), run);
	} else {
		run();
	}
}

function pf_upload_forecast(frm) {
	pf_ensure_period(frm).then(() => pf_open_uploader(frm));
}

function pf_open_uploader(frm) {
	new frappe.ui.FileUploader({
		doctype: frm.is_new() ? null : frm.doctype,
		docname: frm.is_new() ? null : frm.docname,
		folder: "Home",
		make_attachments_public: false,
		allow_multiple: false,
		restrictions: { allowed_file_types: [".xlsx", ".csv"] },
		on_success(file) {
			frappe
				.call({
					method: `${PF_METHOD}.upload_forecast`,
					args: { file_url: file.file_url },
					freeze: true,
				})
				.then((r) => pf_merge_upload(frm, r.message));
		},
	});
}

function pf_merge_upload(frm, result) {
	const by_code = {};
	(frm.doc.items || []).forEach((row) => (by_code[row.item_code] = row));
	let updated = 0;
	const to_add = [];
	result.rows.forEach((values) => {
		const row = by_code[values.item_code];
		if (!row) {
			to_add.push(values);
			return;
		}
		row.forecast_qty = values.forecast_qty;
		if (result.has_opening) row.opening_qty = values.opening_qty;
		row.forecast_kg = pf_kg(row.forecast_qty, row.weight_gms);
		row.opening_kg = pf_kg(row.opening_qty, row.weight_gms);
		updated += 1;
	});
	pf_add_rows(frm, to_add);
	frm.dirty();
	let msg = __("Updated {0} rows, added {1} rows.", [updated, to_add.length]);
	if (result.unmatched.length) {
		msg +=
			"<br><br>" +
			__("Not production items (ignored): {0}", [
				result.unmatched.map((c) => frappe.utils.escape_html(c)).join(", "),
			]);
	}
	frappe.msgprint({ title: __("Upload Forecast"), message: msg });
}

// Full page width on this form (and its grid), back to the user's own setting on leave.
// Only the body class is changed; the user's saved choice (localStorage.container_fullwidth)
// is never written, so leaving restores exactly what they had. Shared by Production Forecast
// and Daily Production Entry: whichever script loads first installs the one router hook.
function slprod_full_width(frm) {
	const doctypes = ["Production Forecast", "Daily Production Entry"];
	const on_form = () => {
		const route = frappe.get_route() || [];
		return route[0] === "Form" && doctypes.includes(route[1]);
	};
	const apply = () => {
		const want = on_form() || JSON.parse(localStorage.container_fullwidth || "false");
		if ($(document.body).hasClass("full-width") !== want) {
			$(document.body).toggleClass("full-width", want).trigger("toggleFullWidth");
		}
	};
	if (!window.__slprod_full_width_hook) {
		window.__slprod_full_width_hook = true;
		frappe.router.on("change", apply);
	}
	if (frm && doctypes.includes(frm.doctype)) apply();
}
