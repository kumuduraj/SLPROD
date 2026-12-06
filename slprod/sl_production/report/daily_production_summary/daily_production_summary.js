// Copyright (c) 2026, Evonet and contributors
// For license information, please see license.txt

(() => {
	const MONTHS = [
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	];
	const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());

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
				options: ["Default UOM", "Kg"],
				default: "Default UOM",
			},
		],

		formatter(value, row, column, data, default_formatter) {
			value = default_formatter(value, row, column, data);
			if (!data) return value;

			if (column.fieldname === "achievement_pct" && data._has_forecast && data.achievement_pct != null) {
				const pct = flt(data.achievement_pct);
				const color = pct >= 90 ? "#2e9e44" : pct >= 50 ? "#d98c00" : "#e03636";
				value = `<span style="color:${color};font-weight:600">${value}</span>`;
			}
			if (data.row_type) {
				value = `<b>${value}</b>`;
			}
			if (data._today_field && column.fieldname === data._today_field) {
				value = `<div style="background:var(--highlight-color);margin:-4px -8px;padding:4px 8px">${value}</div>`;
			}
			return value;
		},
	};
})();
