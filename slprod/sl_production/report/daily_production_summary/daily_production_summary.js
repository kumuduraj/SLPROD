// Copyright (c) 2026, Evonet and contributors
// For license information, please see license.txt

(() => {
	const MONTHS = [
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	];
	const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());

	// Theme variables only, so light and dark (nexus_theme) both work.
	const SECTION_COLORS = {
		"Process Meat": ["var(--bg-blue)", "var(--text-on-blue)"],
		Crumb: ["var(--bg-orange)", "var(--text-on-orange)"],
		"": ["var(--bg-light-gray)", "var(--text-on-light-gray)"],
	};
	const GRAND_TOTAL_BG = "var(--bg-gray)";
	const FROZEN = ["row_no", "item_code", "item_name"];
	const DAY_KG = /^day_kg_(\d+)$/;
	const DAY_QTY = /^day_(\d+)$/;

	const section_colors = (section) => SECTION_COLORS[section || ""] || SECTION_COLORS[""];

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

	// Keep the Grand Total row last whatever the sort direction (siblings are sorted only
	// among themselves in tree mode; the Grand Total is the last root row).
	const make_sort_value = (column) => (cell) => {
		const data = frappe.query_report.data || [];
		const row = data[cell.rowIndex];
		const value = cell.content == null ? "" : cell.content;
		if (!row || row._row_type !== "total") return value;
		const dt = frappe.query_report.datatable;
		const order = dt ? dt.datamanager.getColumn(cell.colIndex).sortOrder : "asc";
		const numeric = ["Int", "Float", "Percent", "Currency"].includes(column.fieldtype);
		if (order === "desc") return numeric ? -Infinity : "";
		return numeric ? Infinity : "￿";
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

		get_datatable_options(options) {
			(options.columns || []).forEach((column) => {
				const fieldname = column.fieldname || column.id;
				if (FROZEN.includes(fieldname)) column.sticky = true;
				column.sortValue = make_sort_value(column);
			});
			return options;
		},

		formatter(value, row, column, data, default_formatter) {
			value = default_formatter(value, row, column, data);
			if (!data) return value;

			const fieldname = column.fieldname;
			const type = data._row_type;
			const day_kg = fieldname.match(DAY_KG);
			const day_qty = fieldname.match(DAY_QTY);
			const day = day_kg ? cint(day_kg[1]) : day_qty ? cint(day_qty[1]) : null;

			if (fieldname === "section" && type === "item" && data.section) {
				const [bg, fg] = section_colors(data.section);
				value = pill(value, bg, fg);
			}
			if (fieldname === "achievement_pct" && data.achievement_pct != null && data._has_forecast) {
				value = achievement_pill(value, flt(data.achievement_pct));
			}

			let bg = null;
			if (type === "total") {
				bg = GRAND_TOTAL_BG;
				value = `<b>${value}</b>`;
			} else if (type === "section") {
				bg = section_colors(data._section)[0];
				value = `<b>${value}</b>`;
			} else if (day_kg && flt(data[fieldname]) > 0) {
				bg = "var(--bg-green)";
			}

			const is_today = day && data._today_day && day === cint(data._today_day);
			if (is_today && !bg) bg = "var(--highlight-color)";
			const today_edge = is_today
				? "box-shadow:inset 0 2px 0 var(--primary-color),inset 0 -2px 0 var(--primary-color);"
				: "";

			return bg || today_edge ? fill(value, bg, today_edge) : value;
		},
	};
})();
