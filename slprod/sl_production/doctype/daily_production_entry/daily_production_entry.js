// Copyright (c) 2026, Evonet and contributors
// For license information, please see license.txt

const DPE_METHOD = "slprod.sl_production.doctype.daily_production_entry.daily_production_entry";
const DPE_DETAIL_MAP = {
	item_name: "item_name",
	section: "custom_production_section",
	category: "custom_production_category",
	uom: "stock_uom",
	weight_gms: "custom_weight_gms",
};

frappe.ui.form.on("Daily Production Entry", {
	setup(frm) {
		frm.set_query("item_code", "items", () => ({ query: "slprod.api.item.item_query" }));
	},

	onload(frm) {
		slprod_full_width(frm);
	},

	refresh(frm) {
		slprod_full_width(frm);
		dpe_setup_qty_navigation(frm);
		dpe_setup_qty_keypad(frm);
		dpe_show_weekday(frm);
		dpe_check_already_entered(frm);
		const grid = frm.fields_dict.items.grid;
		if (frm.doc.docstatus === 0 && (frm.perm[0]?.write || frm.perm[0]?.create)) {
			// top-level button, plus the same action under the Items grid
			frm.add_custom_button(__("Get Items"), () => dpe_get_items(frm));
			grid.add_custom_button(__("Get Items"), () => dpe_get_items(frm));
		} else {
			grid.clear_custom_buttons();
		}
	},

	posting_date(frm) {
		dpe_show_weekday(frm);
		dpe_check_already_entered(frm);
	},

	confirm_additional_production(frm) {
		dpe_check_already_entered(frm);
	},

	items_remove(frm) {
		dpe_calculate_totals(frm);
		dpe_check_already_entered(frm);
	},
});

// 0.1.11: items already in a submitted entry for the same date. The server refuses the save
// unless "Confirm additional production" is ticked; this shows the list while entering and shows
// the tick box only when it is needed (or already ticked).
function dpe_check_already_entered(frm) {
	clearTimeout(frm.__slprod_dup_timer);
	frm.__slprod_dup_timer = setTimeout(() => dpe_run_already_entered(frm), 400);
}

function dpe_run_already_entered(frm) {
	const show_box = (found) =>
		frm.toggle_display("confirm_additional_production", !!(found || frm.doc.confirm_additional_production));
	if (frm.doc.docstatus !== 0) {
		frm.set_intro("");
		return show_box(false);
	}
	const codes = (frm.doc.items || []).filter((r) => r.item_code && flt(r.qty) > 0).map((r) => r.item_code);
	if (!frm.doc.posting_date || !codes.length) {
		frm.set_intro("");
		return show_box(false);
	}
	frappe
		.xcall(`${DPE_METHOD}.get_already_entered`, {
			posting_date: frm.doc.posting_date,
			item_codes: codes,
			name: frm.is_new() ? null : frm.doc.name,
		})
		.then((r) => {
			const found = r && r.message;
			if (found) {
				const hint = frm.doc.confirm_additional_production
					? __("Confirmed as additional production.")
					: __("Tick Confirm additional production if this is a genuine further batch; otherwise remove these rows.");
				frm.set_intro(`${found}<br>${hint}`, "orange");
			} else {
				frm.set_intro("");
			}
			show_box(found);
		});
}

// 0.1.9: the picked date in words under Posting Date, e.g. "Sunday, 6 December 2026".
function dpe_date_in_words(date) {
	return date ? moment(date, "YYYY-MM-DD").format("dddd, D MMMM YYYY") : "";
}

function dpe_show_weekday(frm) {
	frm.set_df_property("posting_date", "description", dpe_date_in_words(frm.doc.posting_date));
}

frappe.ui.form.on("Daily Production Entry Item", {
	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.item_code) return;
		frappe
			.call({ method: "slprod.api.item.get_item_details", args: { item_code: row.item_code } })
			.then((r) => {
				const values = {};
				for (const [field, source] of Object.entries(DPE_DETAIL_MAP)) {
					values[field] = r.message[source] ?? "";
				}
				return frappe.model.set_value(cdt, cdn, values);
			})
			.then(() => dpe_calculate_row(frm, cdt, cdn))
			.then(() => dpe_check_already_entered(frm));
	},
	qty(frm, cdt, cdn) {
		dpe_calculate_row(frm, cdt, cdn);
		dpe_check_already_entered(frm);
	},
});

function dpe_kg(qty, weight) {
	return (flt(qty) * flt(weight)) / 1000;
}

function dpe_calculate_row(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "qty_kg", dpe_kg(row.qty, row.weight_gms));
	dpe_calculate_totals(frm);
}

function dpe_calculate_totals(frm) {
	let nos = 0;
	let kg_uom = 0;
	let total_kg = 0;
	(frm.doc.items || []).forEach((row) => {
		if (row.uom === "Nos") nos += flt(row.qty);
		else if (row.uom === "Kg") kg_uom += flt(row.qty);
		total_kg += dpe_kg(row.qty, row.weight_gms);
	});
	frm.set_value({ total_qty_nos: nos, total_qty_kg_uom: kg_uom, total_kg: total_kg });
}

// Resolve once a Posting Date is set, asking for it first when it is empty.
function dpe_ensure_date(frm) {
	if (frm.doc.posting_date) return Promise.resolve();
	return new Promise((resolve) => {
		frappe.prompt(
			[
				{
					fieldname: "posting_date",
					fieldtype: "Date",
					label: __("Posting Date"),
					reqd: 1,
					default: frappe.datetime.get_today(),
					description: dpe_date_in_words(frappe.datetime.get_today()),
					change() {
						this.set_description(dpe_date_in_words(this.get_value()));
					},
				},
			],
			(values) => frm.set_value("posting_date", values.posting_date).then(resolve),
			__("Production Date"),
			__("Continue")
		);
	});
}

function dpe_get_items(frm) {
	dpe_ensure_date(frm).then(() => dpe_fetch_items(frm));
}

function dpe_fetch_items(frm) {
	frappe
		.call({
			method: `${DPE_METHOD}.get_items`,
			args: { posting_date: frm.doc.posting_date, section: frm.doc.section },
			freeze: true,
		})
		.then((r) => {
			const { rows, forecast } = r.message;
			// keep rows that already have a qty; everything else is reloaded blank
			const kept_rows = {};
			(frm.doc.items || []).forEach((row) => {
				if (flt(row.qty) > 0) kept_rows[row.item_code] = row;
			});
			frm.clear_table("items");
			rows.forEach((values) => {
				const old = kept_rows[values.item_code];
				const row = frm.add_child("items", values);
				if (old) {
					row.qty = old.qty;
					row.qty_kg = dpe_kg(row.qty, row.weight_gms);
					delete kept_rows[values.item_code];
				}
			});
			Object.values(kept_rows).forEach((old) => {
				const row = frm.add_child("items", {
					item_code: old.item_code,
					item_name: old.item_name,
					section: old.section,
					category: old.category,
					uom: old.uom,
					weight_gms: old.weight_gms,
					qty: old.qty,
				});
				row.qty_kg = dpe_kg(row.qty, row.weight_gms);
			});
			frm.refresh_field("items");
			dpe_calculate_totals(frm);
			frappe.show_alert({
				message: forecast
					? __("{0} items loaded in {1} order", [rows.length, forecast])
					: __("{0} items loaded", [rows.length]),
				indicator: "green",
			});
		});
}

// Enter / Tab in the Qty column moves to the Qty of the next row (like the Excel sheet).
// Capture phase, so it runs before the grid's own Tab handler on the input.
function dpe_setup_qty_navigation(frm) {
	const grid = frm.fields_dict.items.grid;
	const wrapper = grid.wrapper.get(0);
	if (!wrapper || wrapper.dataset.slprodQtyNav) return;
	wrapper.dataset.slprodQtyNav = "1";

	wrapper.addEventListener(
		"keydown",
		(e) => {
			const target = e.target;
			if (!target.matches || !target.matches('input[data-fieldname="qty"]')) return;
			if (!(e.key === "Enter" || (e.key === "Tab" && !e.shiftKey))) return;

			const row_el = target.closest(".grid-row");
			const idx = cint(row_el && row_el.getAttribute("data-idx"));
			const current = grid.grid_rows[idx - 1];
			const next = grid.grid_rows[idx];
			if (!current || !next) return;

			e.preventDefault();
			e.stopPropagation();
			const field = current.columns.qty && current.columns.qty.field;
			const value = field ? field.get_input_value() : target.value;
			Promise.resolve(field && field.parse_validate_and_set_in_model(value)).then(() => {
				next.toggle_editable_row(true);
				const input = next.columns.qty && next.columns.qty.field && next.columns.qty.field.$input;
				if (input) input.focus().select();
			});
		},
		true
	);
}

// 0.1.12: numeric keypad on phones for Qty (grid cell and row edit form). The grid creates the
// inputs lazily when a row is edited, so they are tagged as they appear; focusin covers any
// input that appears between two observer callbacks. inputmode only changes the on-screen
// keyboard: desktop typing, parsing and the Enter/Tab navigation above are unchanged.
function dpe_setup_qty_keypad(frm) {
	const wrapper = frm.fields_dict.items.grid.wrapper.get(0);
	if (!wrapper || wrapper.dataset.slprodQtyKeypad) return;
	wrapper.dataset.slprodQtyKeypad = "1";
	const SELECTOR = 'input[data-fieldname="qty"]';
	const tag = (input) => {
		if (input.getAttribute("inputmode") !== "decimal") input.setAttribute("inputmode", "decimal");
	};
	const tag_all = () => wrapper.querySelectorAll(SELECTOR).forEach(tag);
	tag_all();
	wrapper.addEventListener("focusin", (e) => e.target.matches && e.target.matches(SELECTOR) && tag(e.target), true);
	if (window.MutationObserver) {
		new MutationObserver(tag_all).observe(wrapper, { childList: true, subtree: true });
	}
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
