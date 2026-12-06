// Copyright (c) 2026, Evonet and contributors
// For license information, please see license.txt

(() => {
	const MONTHS = [
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	];
	const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());

	// Theme variables only, so light and dark (nexus_theme) both work.
	// [tint/band, text] per section; "" = (No Section).
	const SECTION_COLORS = {
		"Process Meat": ["var(--bg-blue)", "var(--text-on-blue)"],
		Crumb: ["var(--bg-orange)", "var(--text-on-orange)"],
		"": ["var(--bg-purple)", "var(--text-on-purple)"],
	};
	const GRAND_TOTAL_BG = "var(--bg-gray)";
	// Fixed order of the root rows, whatever the sort.
	const ROOT_RANK = { "Process Meat": 0, Crumb: 1, "": 2 };
	const GRAND_TOTAL_RANK = 3;
	const FROZEN = ["row_no", "item_code", "item_name"];
	const NUMERIC = ["Int", "Float", "Percent", "Currency"];
	const DAY_KG = /^day_kg_(\d+)$/;
	const DAY_QTY = /^day_(\d+)$/;

	const section_colors = (section) => SECTION_COLORS[section || ""] || SECTION_COLORS[""];
	const is_empty = (value) => value === null || value === undefined || value === "";

	const root_rank = (row) => {
		if (row._row_type === "total") return GRAND_TOTAL_RANK;
		const rank = ROOT_RANK[row._section || ""];
		return rank === undefined ? GRAND_TOTAL_RANK - 0.5 : rank;
	};

	const pill = (html, bg, fg) =>
		`<span style="background:${bg};color:${fg};border-radius:999px;padding:1px 8px;font-size:var(--text-xs);font-weight:600">${html}</span>`;

	const achievement_pill = (html, pct) => {
		const [bg, fg] =
			pct >= 90
				? ["var(--bg-green)", "var(--text-on-green)"]
				: pct >= 50
				? ["var(--bg-yellow)", "var(--text-on-yellow)"]
				: ["var(--bg-red)", "var(--text-on-red)"];
		return pill(html, bg, fg);
	};

	// Fill the whole cell (cancels the datatable's cell padding).
	const fill = (html, bg, extra = "") =>
		`<div style="background:${bg || "transparent"};margin:calc(-1 * var(--dt-spacer-2));` +
		`padding:var(--dt-spacer-2);height:calc(100% + 2 * var(--dt-spacer-2));${extra}">${html}</div>`;

	// 4 px section band on the frozen "No" cell (a sticky cell, so it is the containing block).
	const band = (color) =>
		`<span style="position:absolute;left:0;top:0;bottom:0;width:4px;background:${color}"></span>`;

	// Sort hook: root rows (sections + Grand Total) get a fixed, direction-aware rank so they
	// keep the same order under asc and desc; items sort normally inside their section
	// (the v16 datatable sorts tree siblings only among themselves).
	const make_sort_value = (column) => (cell) => {
		const data = frappe.query_report.data || [];
		const row = data[cell.rowIndex];
		const value = cell.content == null ? "" : cell.content;
		if (!row || row.indent !== 0) return value;
		const dt = frappe.query_report.datatable;
		const order = dt ? dt.datamanager.getColumn(cell.colIndex).sortOrder : "asc";
		const rank = root_rank(row);
		if (NUMERIC.includes(column.fieldtype)) return order === "desc" ? -rank : rank;
		return "\u0000" + String.fromCharCode(65 + (order === "desc" ? 10 - rank * 2 : rank * 2));
	};

	const tree_action = (report, action) => {
		const rowmanager = report.datatable && report.datatable.rowmanager;
		if (rowmanager) rowmanager[action]();
	};

	frappe.query_reports["Daily Production Summary"] = {
		filters: [
			{
				fieldname: "year",
				label: __("Year"),
				fieldtype: "Int",
				default: today.getFullYear(),
				reqd: 1,
			},
			{
				fieldname: "month",
				label: __("Month"),
				fieldtype: "Select",
				options: MONTHS,
				default: MONTHS[today.getMonth()],
				reqd: 1,
			},
			{
				fieldname: "section",
				label: __("Section"),
				fieldtype: "Select",
				options: ["", "Process Meat", "Crumb", "(No Section)"],
			},
			{
				fieldname: "category",
				label: __("Category"),
				fieldtype: "Select",
				options: ["", "A", "B", "C", "D", "EX", "NA", "(Blank)"],
			},
			{
				fieldname: "item_code",
				label: __("Item"),
				fieldtype: "Link",
				options: "Item",
				get_query: () => ({ query: "slprod.api.item.item_query" }),
			},
			{
				fieldname: "show_daily_as",
				label: __("Show Daily As"),
				fieldtype: "Select",
				options: ["Qty + Kg", "Default UOM", "Kg"],
				default: "Qty + Kg",
			},
		],

		tree: true,
		name_field: "row_key",
		parent_field: "parent_key",
		initial_depth: 1,

		onload(report) {
			report.page.add_inner_button(__("Expand All"), () => tree_action(report, "expandAllNodes"));
			report.page.add_inner_button(__("Collapse All"), () => tree_action(report, "collapseAllNodes"));
		},

		get_datatable_options(options) {
			(options.columns || []).forEach((column) => {
				const fieldname = column.fieldname || column.id;
				if (FROZEN.includes(fieldname)) column.sticky = true;
				column.sortValue = make_sort_value(column);
			});
			return options;
		},

		formatter(value, row, column, data, default_formatter) {
			// None / "" is an empty cell, never 0
			value = is_empty(value) ? "" : default_formatter(value, row, column, data);
			if (!data) return value;

			const fieldname = column.fieldname;
			const type = data._row_type;
			const day_kg = fieldname.match(DAY_KG);
			const day_qty = fieldname.match(DAY_QTY);
			const day = day_kg ? cint(day_kg[1]) : day_qty ? cint(day_qty[1]) : null;

			if (type === "item") {
				if (fieldname === "section" && !is_empty(data.section)) {
					const [bg, fg] = section_colors(data.section);
					value = pill(value, bg, fg);
				}
				if (fieldname === "weight_gms" && !flt(data.weight_gms)) {
					value = `<span style="color:var(--text-on-red);font-weight:600">${value || "0"}</span>`;
				}
				if (fieldname === "row_no") {
					value = band(section_colors(data._section)[0]) + value;
				}
			}
			if (fieldname === "achievement_pct" && !is_empty(data.achievement_pct) && data._has_forecast) {
				value = achievement_pill(value, flt(data.achievement_pct));
			}

			let bg = null;
			let style = "";
			if (type === "total") {
				bg = GRAND_TOTAL_BG;
				value = `<b>${value}</b>`;
			} else if (type === "section") {
				bg = section_colors(data._section)[0];
				value = `<b>${value}</b>`;
				style = "font-size:var(--text-md);";
			} else if (day_kg && flt(data[fieldname]) > 0) {
				bg = "var(--bg-green)";
			}

			const is_today = day && data._today_day && day === cint(data._today_day);
			if (is_today && !bg) bg = "var(--highlight-color)";
			if (is_today) {
				style += "box-shadow:inset 0 2px 0 var(--primary-color),inset 0 -2px 0 var(--primary-color);";
			}

			return bg || style ? fill(value, bg, style) : value;
		},
	};
})();
