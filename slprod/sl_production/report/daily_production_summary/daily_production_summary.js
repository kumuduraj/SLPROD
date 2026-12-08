// Copyright (c) 2026, Evonet and contributors
// For license information, please see license.txt

(() => {
	const REPORT = "Daily Production Summary";
	const MONTHS = [
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	];
	const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());

	// Theme variables only, so light and dark (nexus_theme) both work.
	// [tint/band, text, css suffix] per section; "" = (No Section).
	const SECTION_COLORS = {
		"Process Meat": ["var(--bg-blue)", "var(--text-on-blue)", "pm"],
		Crumb: ["var(--bg-orange)", "var(--text-on-orange)", "crumb"],
		"": ["var(--bg-purple)", "var(--text-on-purple)", "none"],
	};
	const GRAND_TOTAL_BG = "var(--bg-gray)";
	// Category pills (item rows): [background, text]
	const CATEGORY_COLORS = {
		A: ["var(--bg-green)", "var(--text-on-green)"],
		B: ["var(--bg-blue)", "var(--text-on-blue)"],
		C: ["var(--bg-yellow)", "var(--text-on-yellow)"],
		D: ["var(--bg-orange)", "var(--text-on-orange)"],
		EX: ["var(--bg-purple)", "var(--text-on-purple)"],
		NA: ["var(--bg-gray)", "var(--text-on-gray)"],
	};
	// Decimals per numeric column. The stock Float formatter cannot show 0 decimals (precision 0
	// falls back to the system float precision, 3), so numbers are formatted here.
	const WHOLE = ["forecast_nos", "output_nos"];
	const UOM_QTY = ["forecast_qty", "opening_qty", "output_qty"];
	const decimals_for = (fieldname, data, value) => {
		if (fieldname === "weight_gms") return Number.isInteger(flt(value)) ? 0 : 3; // as stored
		if (WHOLE.includes(fieldname)) return 0;
		if (UOM_QTY.includes(fieldname) || DAY_QTY.test(fieldname)) return data && data.uom === "Nos" ? 0 : 2;
		return 2; // kg columns, Kg-UOM columns, Achievement %
	};
	const right = (html) => `<div style="text-align:right">${html}</div>`;
	// Fixed order of the root rows, whatever the sort.
	const ROOT_RANK = { "Process Meat": 0, Crumb: 1, "": 2 };
	const GRAND_TOTAL_RANK = 3;
	const FROZEN = ["item_code", "item_name"];
	// 0.1.12 phones (< 768 px, decided when the grid is built): only Item Code is frozen and
	// Description is narrowed (ellipsis via STYLE), so the day columns get the rest of the screen.
	const PHONE_MAX = 767.98;
	const is_phone = () => window.matchMedia(`(max-width: ${PHONE_MAX}px)`).matches;
	const PHONE_FROZEN = ["item_code"];
	const PHONE_DESCRIPTION_WIDTH = 140;
	const NUMERIC = ["Int", "Float", "Percent", "Currency"];
	const DAY_KG = /^day_kg_(\d+)$/;
	const DAY_QTY = /^day_(\d+)$/;

	// Totals panel (sticky at the bottom of the page): [key, label, decimals | "pct"].
	const PANEL_COLUMNS = [
		["forecast_kg", __("Forecast Kg"), 2],
		["output_kg", __("Output Kg"), 2],
		["balance_kg", __("To be Produced Kg"), 2],
		["achievement_pct", __("Achievement %"), "pct"],
		["today_kg", __("Today Kg"), 2],
		["forecast_nos", __("Forecast Nos"), 0],
		["output_nos", __("Output Nos"), 0],
		["forecast_kg_uom", __("Forecast (Kg UOM)"), 2],
		["output_kg_uom", __("Output (Kg UOM)"), 2],
	];
	// Day columns: (UOM) = output in the item's UOM, (Kg) = converted to kg.
	const DAY_COLORS = { qty: "var(--bg-yellow)", kg: "var(--bg-green)" };
	// 0.1.13: today is the Gills red (the skin's --primary); frame 3 px, inset box-shadows only so
	// the datatable's cell borders and virtual scrolling cannot break it.
	const TODAY_LINE = "var(--primary)";
	const TODAY_FRAME = 3;
	const TODAY_SUFFIX = ` \u2022 ${__("Today")}`;
	// today's pair keeps its yellow / green identity, one step stronger: mixed with the hue's own
	// dark shade (mixing in red turned the green a muddy tan; the red is in the header and frame)
	const DAY_STRONG = { qty: "var(--text-on-yellow)", kg: "var(--text-on-green)" };
	const today_bg = (kind) => `color-mix(in srgb, ${DAY_COLORS[kind]}, ${DAY_STRONG[kind]} 15%)`;
	const TODAY_EXTRA_WIDTH = 56; // room for " • Today" in the header
	const PANEL_STATE_KEY = "slprod.daily_production_summary.panel_collapsed";
	const ACTIVE_CLASS = "slprod-dps-active";
	const STATUS_CLASS = "slprod-dps-status-hidden";

	const STYLE = `
	/* 0.1.9: the report always shows live numbers (slprod_desk_v3.js re-runs it on every return and
	   when production data changes), so Frappe's "This report was generated X minutes ago" status
	   line is hidden for this report only (class set in render_panel, removed on leaving). */
	.${STATUS_CLASS} { display: none !important; }
	/* 4 px section band on the frozen Item Code cell (full cell height) */
	.${ACTIVE_CLASS} .dt-cell:has(.slprod-band--pm) { box-shadow: inset 4px 0 0 var(--bg-blue); }
	.${ACTIVE_CLASS} .dt-cell:has(.slprod-band--crumb) { box-shadow: inset 4px 0 0 var(--bg-orange); }
	.${ACTIVE_CLASS} .dt-cell:has(.slprod-band--none) { box-shadow: inset 4px 0 0 var(--bg-purple); }
	/* whole-cell tint of the first (tree) column on section / Grand Total rows */
	.${ACTIVE_CLASS} .dt-cell:has(.slprod-tint--pm) { background-color: var(--bg-blue); }
	.${ACTIVE_CLASS} .dt-cell:has(.slprod-tint--crumb) { background-color: var(--bg-orange); }
	.${ACTIVE_CLASS} .dt-cell:has(.slprod-tint--none) { background-color: var(--bg-purple); }
	.${ACTIVE_CLASS} .dt-cell:has(.slprod-tint--total) { background-color: var(--bg-gray); }
	/* the grid gives up exactly the panel's height, so the panel never covers its last row */
	.${ACTIVE_CLASS} .report-wrapper .dt-scrollable {
		height: max(200px, calc(100vh - 240px - var(--slprod-panel-h, 0px))) !important;
	}
	@media (max-width: 767.98px) {
		.${ACTIVE_CLASS} .report-wrapper .dt-scrollable {
			height: max(200px, calc(100vh - 260px - var(--slprod-panel-h, 0px))) !important;
		}
	}
	.slprod-dps-panel {
		position: sticky; bottom: 0; z-index: 5;
		margin: 0 15px 8px; background: var(--card-bg); color: var(--text-color);
		border: 1px solid var(--border-color); border-radius: var(--border-radius-md);
		box-shadow: var(--shadow-md); font-size: var(--text-sm);
	}
	.slprod-dps-panel__scroll { overflow-x: auto; border-radius: inherit; }
	.slprod-dps-panel table { width: 100%; border-collapse: separate; border-spacing: 0; white-space: nowrap; }
	.slprod-dps-panel th, .slprod-dps-panel td {
		padding: 4px 10px; border-bottom: 1px solid var(--border-color); text-align: right;
		font-feature-settings: "tnum";
	}
	.slprod-dps-panel tr:last-child td { border-bottom: 0; }
	.slprod-dps-panel th { color: var(--text-muted); font-weight: 500; background: var(--card-bg); }
	.slprod-dps-panel th:first-child, .slprod-dps-panel td:first-child {
		text-align: left; position: sticky; left: 0; z-index: 1; background: inherit;
	}
	.slprod-dps-panel th:first-child { background: var(--card-bg); }
	.slprod-dps-panel tr { background: var(--card-bg); }
	.slprod-dps-panel tr[data-row-type="total"] { font-weight: 700; }
	.slprod-dps-panel.is-collapsed tr[data-row-type="section"] { display: none; }
	.slprod-dps-panel__toggle {
		border: 0; background: transparent; color: var(--text-color); padding: 0 4px 0 0;
		cursor: pointer; display: inline-flex; align-items: center; gap: 4px; font-weight: 600;
	}
	.slprod-dps-legend {
		margin: 0 15px 6px; color: var(--text-muted); font-size: var(--text-xs);
		white-space: nowrap; overflow-x: auto;
	}
	.slprod-dps-legend__sep { margin: 0 8px; }
	/* 0.1.12 phones: the panel sits under the grid instead of floating over it, and the grid is
	   sized so that, scrolled past the filters, grid + panel fill the screen above the bottom bar.
	   Description cells end in an ellipsis; the legend wraps instead of being cut off. */
	@media (max-width: 767.98px) {
		.${ACTIVE_CLASS} .report-wrapper .dt-scrollable {
			height: max(240px, calc(100vh - 215px - var(--slprod-panel-h, 0px))) !important;
		}
		.${ACTIVE_CLASS} .slprod-dps-panel { position: static; }
		.${ACTIVE_CLASS} .slprod-dps-panel__toggle { min-height: 40px; padding-right: 8px; }
		.${ACTIVE_CLASS} .slprod-dps-legend { white-space: normal; }
	}
	@media print { .slprod-dps-panel { display: none !important; } }
	`;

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

	// Sort hook: root rows (sections + Grand Total) get a fixed, direction-aware rank so they
	// keep the same order under asc and desc; items sort normally inside their section
	// (the v16 datatable sorts tree siblings only among themselves). No sort = Excel order.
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

	const day_of = (fieldname) => {
		const m = fieldname.match(DAY_KG) || fieldname.match(DAY_QTY);
		return m ? cint(m[1]) : null;
	};
	const show_daily_as = () =>
		(frappe.query_report.get_filter_value && frappe.query_report.get_filter_value("show_daily_as")) || "Qty + Kg";
	// Today's pair is framed: left edge on the first column of the day, right edge on the last.
	const today_edges = (fieldname) => {
		if (show_daily_as() !== "Qty + Kg") return ["left", "right"];
		return DAY_KG.test(fieldname) ? ["right"] : ["left"];
	};
	const edge_shadow = (edges, top = false, bottom = false) =>
		[
			edges.includes("left") ? `inset ${TODAY_FRAME}px 0 0 ${TODAY_LINE}` : "",
			edges.includes("right") ? `inset -${TODAY_FRAME}px 0 0 ${TODAY_LINE}` : "",
			top ? `inset 0 ${TODAY_FRAME}px 0 ${TODAY_LINE}` : "",
			bottom ? `inset 0 -${TODAY_FRAME}px 0 ${TODAY_LINE}` : "",
		]
			.filter(Boolean)
			.join(",");

	// Weekday tooltip on day headers, e.g. "Tuesday, 1 December 2026". 0.1.13: today's two
	// headers also get " • Today" -- on screen only (export re-runs the report on the server, so
	// exported headers keep the report's own labels).
	let day_title_observer = null;
	const set_day_titles = (datatable) => {
		const today_day = cint(((frappe.query_report.data || [])[0] || {})._today_day);
		datatable.datamanager.getColumns().forEach((column) => {
			if (!column.day_title) return;
			const header = datatable.header.querySelector(`.dt-cell--header-${column.colIndex}`);
			if (!header) return;
			const content = header.querySelector(".dt-cell__content");
			[header, content].forEach((el) => {
				if (el && el.getAttribute("title") !== column.day_title) el.setAttribute("title", column.day_title);
			});
			const is_today = today_day && day_of(column.fieldname || column.id || "") === today_day;
			if (content && is_today && !content.querySelector(".slprod-today-suffix")) {
				$(`<span class="slprod-today-suffix">${frappe.utils.escape_html(TODAY_SUFFIX)}</span>`).appendTo(content);
			}
		});
	};

	// Column colours for the header AND every cell of a day column, generated per render
	// because the column indexes depend on Show Daily As. Section / Grand Total rows paint
	// their own tint on top (fill()), so the row tint wins there.
	const style_day_columns = (datatable) => {
		const dm = datatable && datatable.datamanager;
		if (!dm) return;
		const scope = `.${ACTIVE_CLASS} .report-wrapper`;
		const pairs = show_daily_as() === "Qty + Kg";
		const data = frappe.query_report.data || [];
		const today_day = cint((data[0] || {})._today_day);
		// the Grand Total row is the last row in every sort order: today's frame closes on it
		const total_index = data.findIndex((row) => row && row._row_type === "total");
		const rules = [];
		dm.getColumns().forEach((column) => {
			const fieldname = column.fieldname || column.id || "";
			if (fieldname === "item_name") {
				// phones: the narrowed Description ends in an ellipsis
				rules.push(
					`@media (max-width: ${PHONE_MAX}px) { ${scope} .dt-cell--col-${column.colIndex} .dt-cell__content ` +
						`{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } }`
				);
			}
			const day = day_of(fieldname);
			if (!day) return;
			const kind = DAY_KG.test(fieldname) ? "kg" : "qty";
			const cell = `${scope} .dt-cell--col-${column.colIndex}`;
			rules.push(
				`${cell}:not(.dt-cell--filter) { background-color: ${DAY_COLORS[kind]};${
					kind === "kg" ? " font-weight: 700;" : ""
				} }`
			);
			// Frappe paints header contents with --subtle-fg; let the column colour show through
			rules.push(`${cell}.dt-cell--header .dt-cell__content { background-color: transparent; }`);
			if (pairs && kind === "qty") {
				rules.push(`${cell} { border-left: 2px solid var(--dark-border-color); }`);
			}
			if (day === today_day) {
				const edges = today_edges(fieldname);
				rules.push(
					`${cell}:not(.dt-cell--filter) { background-color: ${today_bg(kind)}; box-shadow: ${edge_shadow(edges)}; }`
				);
				rules.push(
					`${cell}.dt-cell--header { background-color: ${TODAY_LINE}; box-shadow: ${edge_shadow(edges, true)}; }`
				);
				rules.push(`${cell}.dt-cell--header .dt-cell__content { color: #fff !important; font-weight: 700; }`);
				rules.push(`${cell}.dt-cell--header .dt-dropdown__toggle { color: #fff !important; }`);
				rules.push(`${cell}.dt-cell--header .slprod-today-suffix { white-space: nowrap; }`);
				if (total_index >= 0) {
					rules.push(
						`${scope} .dt-row-${total_index} .dt-cell--col-${column.colIndex} ` +
							`{ box-shadow: ${edge_shadow(edges, false, true)}; }`
					);
				}
			} else if (today_day && day > today_day) {
				// days still to come this month: half strength, so the eye goes to today and the past
				rules.push(`${cell}:not(.dt-cell--filter) { opacity: 0.5; }`);
			}
		});
		set_day_titles(datatable);
		// the datatable re-renders header cells (e.g. on sort) and resets their title
		if (day_title_observer) day_title_observer.disconnect();
		if (window.MutationObserver && datatable.header) {
			day_title_observer = new MutationObserver(() => set_day_titles(datatable));
			day_title_observer.observe(datatable.header, { childList: true, subtree: true });
		}
		ensure_style();
		$("#slprod-dps-daycols").remove();
		$(`<style id="slprod-dps-daycols">${rules.join("\n")}</style>`).appendTo(document.head);
	};

	const swatch = (bg, border = "1px solid var(--border-color)") =>
		`<span style="display:inline-block;width:14px;height:12px;border-radius:3px;background:${bg};` +
		`border:${border};vertical-align:-2px;margin-right:4px"></span>`;

	const render_legend = (report) => {
		const mode = show_daily_as();
		const parts = [];
		if (mode !== "Kg") parts.push(swatch(DAY_COLORS.qty) + __("Day output in item UOM (Nos/Kg)"));
		if (mode !== "Default UOM") parts.push(swatch(DAY_COLORS.kg) + `<b>${__("Day output converted to Kg")}</b>`);
		parts.push(swatch(TODAY_LINE, `1px solid ${TODAY_LINE}`) + __("Today"));
		$(`<div class="slprod-dps-legend">${parts.join('<span class="slprod-dps-legend__sep">·</span>')}</div>`)
			.insertBefore(report.$report);
	};

	// The datatable sizes its row counter from the text width + 22 px, which truncates
	// 3-digit numbers ("3…") with the v16 cell padding. Widen it the way a column resize does.
	const fit_row_counter = (datatable) => {
		const dm = datatable && datatable.datamanager;
		const column = dm && dm.getColumnById("_rowIndex");
		if (!column) return;
		const width = String(dm.getRowCount()).length * 9 + 30;
		if (column.width >= width) return;
		column.width = width;
		datatable.columnmanager.setColumnHeaderWidth(column.colIndex);
		datatable.columnmanager.setColumnWidth(column.colIndex);
		datatable.style.refreshStickyColumns();
		datatable.style.setBodyStyle();
	};

	// 0.1.13: bring today's pair to just right of the frozen columns (current month only; other
	// months have no _today_day). Runs after every refresh: open, Refresh, filter change.
	const scroll_to_today = (report) => {
		const datatable = report.datatable;
		const today_day = cint(((report.data || [])[0] || {})._today_day);
		if (!datatable || !today_day || !datatable.bodyScrollable) return;
		const column = datatable.datamanager
			.getColumns()
			.find((c) => day_of(c.fieldname || c.id || "") === today_day);
		const header = column && datatable.header.querySelector(`.dt-cell--header-${column.colIndex}`);
		if (!header) return;
		// right edge of the frozen block = right edge of the last sticky header cell
		let frozen_right = datatable.bodyScrollable.getBoundingClientRect().left;
		datatable.header.querySelectorAll(".dt-row-header .dt-cell--header").forEach((el) => {
			if (getComputedStyle(el).position === "sticky") {
				frozen_right = Math.max(frozen_right, el.getBoundingClientRect().right);
			}
		});
		const scroller = datatable.bodyScrollable;
		scroller.scrollLeft = Math.max(0, scroller.scrollLeft + header.getBoundingClientRect().left - frozen_right);
	};

	const tree_action = (report, action) => {
		const rowmanager = report.datatable && report.datatable.rowmanager;
		if (rowmanager) rowmanager[action]();
	};

	// ---- totals panel ------------------------------------------------------------------
	// Stored choice wins; with none, phones start collapsed (Grand Total only), wider screens open.
	const panel_collapsed = () => {
		let stored = null;
		try {
			stored = localStorage.getItem(PANEL_STATE_KEY);
		} catch (e) {
			stored = null;
		}
		if (stored === "1" || stored === "0") return stored === "1";
		return is_phone();
	};
	const set_panel_collapsed = (flag) => {
		try {
			localStorage.setItem(PANEL_STATE_KEY, flag ? "1" : "0");
		} catch (e) {
			// private mode / storage disabled: the state just is not remembered
		}
	};

	const ensure_style = () => {
		if (document.getElementById("slprod-dps-style")) return;
		$(`<style id="slprod-dps-style">${STYLE}</style>`).appendTo(document.head);
	};

	let panel_observer = null;
	const remove_panel = () => {
		if (panel_observer) panel_observer.disconnect();
		panel_observer = null;
		$(".slprod-dps-panel, .slprod-dps-legend").remove();
		$(`.${ACTIVE_CLASS}`).each((_, el) => el.style.removeProperty("--slprod-panel-h"));
		$(`.${ACTIVE_CLASS}`).removeClass(ACTIVE_CLASS);
		$(`.${STATUS_CLASS}`).removeClass(STATUS_CLASS);
	};

	let route_hooked = false;
	const hook_route = () => {
		if (route_hooked) return;
		route_hooked = true;
		// frappe.query_report is one page object reused for every report: drop the panel
		// and the scoped styles as soon as another route is shown.
		frappe.router.on("change", () => {
			const route = frappe.get_route();
			if (!(route[0] === "query-report" && route[1] === REPORT)) {
				remove_panel();
				$("#slprod-dps-daycols").remove();
				if (day_title_observer) day_title_observer.disconnect();
				day_title_observer = null;
			}
		});
	};

	const panel_value = (value, decimals) => {
		if (is_empty(value)) return "—";
		if (decimals === "pct") {
			return achievement_pill(`${format_number(value, null, 2)} %`, flt(value));
		}
		return format_number(value, null, decimals);
	};

	const panel_row = (line) => {
		const bg =
			line.row_type === "total" ? GRAND_TOTAL_BG : section_colors(line.section)[0];
		const cells = PANEL_COLUMNS.map(([key, , decimals]) => `<td>${panel_value(line[key], decimals)}</td>`);
		return (
			`<tr data-row-type="${line.row_type}" data-key="${frappe.utils.escape_html(line.key)}" style="background:${bg}">` +
			`<td>${frappe.utils.escape_html(line.label)}</td>${cells.join("")}</tr>`
		);
	};

	const render_panel = (report) => {
		remove_panel();
		const data = report.data || [];
		const holder = data.find((row) => row && row._panel);
		if (!holder || !report.$report) return;

		ensure_style();
		hook_route();
		render_legend(report);
		const collapsed = panel_collapsed();
		const head = PANEL_COLUMNS.map(([, label]) => `<th>${frappe.utils.escape_html(label)}</th>`);
		const $panel = $(`
			<div class="slprod-dps-panel${collapsed ? " is-collapsed" : ""}">
				<div class="slprod-dps-panel__scroll">
					<table>
						<thead><tr>
							<th><button type="button" class="slprod-dps-panel__toggle"
								aria-expanded="${collapsed ? "false" : "true"}"
								title="${__("Show / hide section rows")}"></button></th>
							${head.join("")}
						</tr></thead>
						<tbody>${holder._panel.map(panel_row).join("")}</tbody>
					</table>
				</div>
			</div>`);

		const $toggle = $panel.find(".slprod-dps-panel__toggle");
		const paint_toggle = (is_collapsed) => {
			$toggle
				.html(`${frappe.utils.icon(is_collapsed ? "chevron-up" : "chevron-down", "sm")}${__("Totals")}`)
				.attr("aria-expanded", is_collapsed ? "false" : "true");
		};
		paint_toggle(collapsed);
		$toggle.on("click", () => {
			const now = !$panel.hasClass("is-collapsed");
			$panel.toggleClass("is-collapsed", now);
			set_panel_collapsed(now);
			paint_toggle(now);
		});

		$panel.insertAfter(report.$report);
		const scope = report.page.main.get(0);
		scope.classList.add(ACTIVE_CLASS);
		// the report page's own status line ("This report was generated X minutes ago")
		if (report.$status) report.$status.addClass(STATUS_CLASS);
		const sync_height = () =>
			scope.style.setProperty("--slprod-panel-h", `${$panel.get(0).offsetHeight + 8}px`);
		sync_height();
		if (window.ResizeObserver) {
			panel_observer = new ResizeObserver(sync_height);
			panel_observer.observe($panel.get(0));
		}
	};

	frappe.query_reports[REPORT] = {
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
			// Always open in "Qty + Kg", whatever the last-used filters or the URL say. onload runs
			// after the saved/route filters are applied and before the first refresh, with refresh
			// suppressed, so this only sets the starting value; switching in the session still works.
			const show_daily_as = report.get_filter("show_daily_as");
			if (show_daily_as && show_daily_as.get_value() !== "Qty + Kg") {
				return show_daily_as.set_value("Qty + Kg");
			}
		},

		after_datatable_render(datatable) {
			fit_row_counter(datatable);
			style_day_columns(datatable);
		},

		after_refresh(report) {
			render_panel(report);
			// after the datatable has laid out its columns
			requestAnimationFrame(() => scroll_to_today(report));
		},

		get_datatable_options(options) {
			const phone = is_phone();
			const frozen = phone ? PHONE_FROZEN : FROZEN;
			const today_day = cint(((options.data || frappe.query_report.data || [])[0] || {})._today_day);
			(options.columns || []).forEach((column) => {
				const fieldname = column.fieldname || column.id;
				if (frozen.includes(fieldname)) column.sticky = true;
				if (phone && fieldname === "item_name") column.width = PHONE_DESCRIPTION_WIDTH;
				// on screen only: export re-runs the report on the server with its own widths
				if (today_day && day_of(fieldname || "") === today_day) column.width = cint(column.width || 120) + TODAY_EXTRA_WIDTH;
				column.sortValue = make_sort_value(column);
			});
			return options;
		},

		formatter(value, row, column, data, default_formatter) {
			const fieldname = column.fieldname;
			const raw = value;
			// None / "" is an empty cell, never 0
			if (is_empty(value)) value = "";
			else if (fieldname === "achievement_pct") value = `${format_number(raw, null, 2)} %`;
			else if (NUMERIC.includes(column.fieldtype)) value = format_number(raw, null, decimals_for(fieldname, data, raw));
			else value = default_formatter(value, row, column, data);
			if (!data) return NUMERIC.includes(column.fieldtype) && value !== "" ? right(value) : value;

			const type = data._row_type;
			const day_kg = fieldname.match(DAY_KG);
			const day_qty = fieldname.match(DAY_QTY);
			const day = day_kg ? cint(day_kg[1]) : day_qty ? cint(day_qty[1]) : null;

			if (type === "item") {
				if (fieldname === "section" && !is_empty(data.section)) {
					const [bg, fg] = section_colors(data.section);
					value = pill(value, bg, fg);
				}
				if (fieldname === "category" && CATEGORY_COLORS[data.category]) {
					const [bg, fg] = CATEGORY_COLORS[data.category];
					value = pill(value, bg, fg);
				}
				if (fieldname === "weight_gms" && !flt(data.weight_gms)) {
					value = `<span style="color:var(--text-on-red);font-weight:600">${value || "0"}</span>`;
				}
				if (fieldname === "item_code") {
					// marker only; the band itself is the cell's inset shadow (see STYLE)
					value = `<span class="slprod-band slprod-band--${section_colors(data._section)[2]}"></span>${value}`;
				}
			}
			if (fieldname === "achievement_pct" && !is_empty(data.achievement_pct) && data._has_forecast) {
				value = achievement_pill(value, flt(data.achievement_pct));
			}
			if (NUMERIC.includes(column.fieldtype) && value !== "") value = right(value);

			if (fieldname === "item_code" && type !== "item") {
				// first (tree) column: tint the whole sticky cell, not a box inside the tree node
				const suffix = type === "total" ? "total" : section_colors(data._section)[2];
				return `<span class="slprod-tint slprod-tint--${suffix}"></span>`;
			}

			let bg = null;
			let style = "";
			// bold via the fill div (a <b> around the right-aligned block div would split it)
			if (type === "total") {
				bg = GRAND_TOTAL_BG;
				style = "font-weight:700;";
			} else if (type === "section") {
				bg = section_colors(data._section)[0];
				style = "font-weight:700;font-size:var(--text-md);";
			}

			// item rows get column colour + today's outline from the per-render stylesheet; tinted
			// rows cover the cell with fill(), so they repeat today's outline themselves
			const is_today = day && data._today_day && day === cint(data._today_day);
			if (is_today && bg) style += `box-shadow:${edge_shadow(today_edges(fieldname), false, type === "total")};`;

			return bg || style ? fill(value, bg, style) : value;
		},
	};
})();
