// Copyright (c) 2026, Evonet and contributors
// For license information, please see license.txt

frappe.pages["production-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Production Dashboard"),
		single_column: true,
	});
	wrapper.slprod_dashboard = new SLProdDashboard(page, wrapper);
};

frappe.pages["production-dashboard"].on_page_show = function (wrapper) {
	if (wrapper.slprod_dashboard) wrapper.slprod_dashboard.on_show();
};

class SLProdDashboard {
	static MONTHS = [
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	];
	static ROUTE = "production-dashboard";
	static REFRESH_MS = 5 * 60 * 1000;
	static DAYS_KEY = "slprod.dashboard.show_days";
	// same category colours as the Daily Production Summary report: [background, text]
	static CATEGORY_COLORS = {
		A: ["var(--bg-green)", "var(--text-on-green)"],
		B: ["var(--bg-blue)", "var(--text-on-blue)"],
		C: ["var(--bg-yellow)", "var(--text-on-yellow)"],
		D: ["var(--bg-orange)", "var(--text-on-orange)"],
		EX: ["var(--bg-purple)", "var(--text-on-purple)"],
		NA: ["var(--bg-gray)", "var(--text-on-gray)"],
	};

	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.sort = { field: null, dir: 1 };
		this.search = "";
		this.show_days = this.load_show_days();
		this.charts = {};
		this.ready = false;

		this.make_layout();
		this.make_filters();
		this.make_buttons();
		this.ready = true;
		this.refresh();
		this.timer = setInterval(() => this.auto_refresh(), SLProdDashboard.REFRESH_MS);
	}

	// ------------------------------------------------------------ permissions
	static can_edit_forecast() {
		return frappe.session.user === "Administrator" || frappe.user.has_role(["Production Manager", "System Manager"]);
	}

	static can_create_entry() {
		return frappe.model.can_create("Daily Production Entry");
	}

	// ------------------------------------------------------------ layout
	make_layout() {
		this.$body = $(`
			<div class="slprod-dash">
				<div class="slprod-filters"></div>
				<div class="slprod-banner" style="display:none"></div>
				<div class="slprod-grid slprod-kpis"></div>
				<div class="slprod-grid slprod-sections"></div>
				<div class="slprod-grid slprod-charts">
					<div class="slprod-card"><div class="slprod-card-title">${__("Daily output Kg vs required Kg/day")}</div><div class="slprod-chart-daily"></div></div>
					<div class="slprod-card"><div class="slprod-card-title">${__("Cumulative output Kg vs forecast")}</div><div class="slprod-chart-cumulative"></div></div>
					<div class="slprod-card"><div class="slprod-card-title">${__("Achievement % by Category")}</div><div class="slprod-chart-category"></div></div>
				</div>
				<div class="slprod-card">
					<div class="slprod-table-tools">
						<div class="slprod-card-title" style="margin:0">${__("Items")}</div>
						<input type="search" class="slprod-search" placeholder="${__("Search item, description, category")}">
						<label style="margin:0"><input type="checkbox" class="slprod-show-days"> ${__("Show Daily Columns")}</label>
						<a class="slprod-open-report" style="margin-left:auto">${__("Open Report")} →</a>
					</div>
					<div class="slprod-table-wrap"><table class="slprod-table"></table></div>
				</div>
			</div>`).appendTo(this.page.main);

		this.$body.find(".slprod-search").on("input", (e) => {
			this.search = (e.target.value || "").toLowerCase();
			this.render_table();
		});
		this.$body.find(".slprod-show-days").prop("checked", this.show_days).on("change", (e) => {
			this.show_days = e.target.checked;
			this.save_show_days();
			this.scroll_today_pending = true;
			this.render_table();
		});
		this.$body.find(".slprod-open-report").on("click", () => this.open_report());
	}

	make_filters() {
		const $filters = this.$body.find(".slprod-filters");
		const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());
		const year = today.getFullYear();
		const control = (df) => {
			const c = frappe.ui.form.make_control({
				df: { ...df, change: () => this.ready && this.refresh() },
				parent: $("<div>").appendTo($filters),
				render_input: true,
			});
			c.refresh();
			return c;
		};
		this.f_month = control({
			fieldtype: "Select",
			fieldname: "month",
			label: __("Month"),
			options: SLProdDashboard.MONTHS.map((m) => ({ value: m, label: __(m) })),
		});
		this.f_year = control({
			fieldtype: "Select",
			fieldname: "year",
			label: __("Year"),
			options: [year - 2, year - 1, year, year + 1].map(String),
		});
		this.f_section = control({
			fieldtype: "Select",
			fieldname: "section",
			label: __("Section"),
			options: ["", "Process Meat", "Crumb", "(No Section)"],
		});
		this.f_category = control({
			fieldtype: "Select",
			fieldname: "category",
			label: __("Category"),
			options: ["", "A", "B", "C", "D", "EX", "NA", "(Blank)"],
		});
		this.f_month.set_input(SLProdDashboard.MONTHS[today.getMonth()]);
		this.f_year.set_input(String(year));
		this.$updated = $(`<div class="slprod-updated"></div>`).appendTo($filters);
	}

	make_buttons() {
		if (SLProdDashboard.can_create_entry()) {
			// short_label: below md Frappe shows "New Entry" instead of an icon-only button
			// (the "add" icon has no glyph in the v16 icon set, so phones showed an empty square)
			this.page.set_primary_action(
				{ label: __("New Daily Production Entry"), short_label: __("New Entry") },
				() => frappe.new_doc("Daily Production Entry"),
				"add"
			);
		}
		if (SLProdDashboard.can_edit_forecast()) {
			this.page.add_inner_button(__("Edit Forecast"), () => this.edit_forecast());
		}
		this.page.add_inner_button(__("Open Report"), () => this.open_report());
		this.page.set_secondary_action(__("Refresh"), () => this.refresh(), "refresh");
	}

	// ------------------------------------------------------------ data
	get_args() {
		return {
			year: cint(this.f_year.get_value()),
			month: this.f_month.get_value(),
			section: this.f_section.get_value() || null,
			category: this.f_category.get_value() || null,
		};
	}

	async refresh() {
		if (this.loading) return;
		this.loading = true;
		try {
			const r = await frappe.call({
				method: "slprod.api.production.get_summary",
				args: this.get_args(),
			});
			this.data = r.message;
			this.last_refresh = Date.now();
			this.render();
		} finally {
			this.loading = false;
		}
	}

	auto_refresh() {
		if (document.hidden) return;
		if (frappe.get_route_str() !== SLProdDashboard.ROUTE) return;
		this.refresh();
	}

	on_show() {
		if (this.last_refresh && Date.now() - this.last_refresh > 60 * 1000) this.refresh();
	}

	load_show_days() {
		try {
			return localStorage.getItem(SLProdDashboard.DAYS_KEY) === "1";
		} catch (e) {
			return false;
		}
	}

	save_show_days() {
		try {
			localStorage.setItem(SLProdDashboard.DAYS_KEY, this.show_days ? "1" : "0");
		} catch (e) {
			// storage unavailable (private mode) - keep the in-memory state only
		}
	}

	// ------------------------------------------------------------ actions
	edit_forecast() {
		const args = this.get_args();
		if (this.data && this.data.forecast) {
			frappe.set_route("Form", "Production Forecast", this.data.forecast);
			return;
		}
		frappe.flags.slprod_prefill_forecast = true;
		frappe.new_doc("Production Forecast", { year: args.year, month: args.month });
	}

	open_report() {
		const args = this.get_args();
		const options = { year: args.year, month: args.month };
		if (args.section) options.section = args.section;
		if (args.category) options.category = args.category;
		frappe.set_route("query-report", "Daily Production Summary", options);
	}

	// ------------------------------------------------------------ formatting
	static kg(value) {
		if (value === null || value === undefined) return "—";
		return `${format_number(value, null, 2)} kg`;
	}

	static num(value, decimals = 2) {
		if (value === null || value === undefined) return "—";
		return format_number(value, null, decimals);
	}

	static pct(value) {
		if (value === null || value === undefined) return "—";
		return `${format_number(value, null, 2)} %`;
	}

	static status(value) {
		if (value === null || value === undefined) return "";
		if (value >= 90) return "green";
		if (value >= 50) return "amber";
		return "red";
	}

	static esc(value) {
		return frappe.utils.escape_html(value === null || value === undefined ? "" : String(value));
	}

	// ------------------------------------------------------------ render
	render() {
		const d = this.data;
		this.$updated.text(__("Updated {0}", [frappe.datetime.now_time()]));
		const $banner = this.$body.find(".slprod-banner");
		if (d.no_forecast) {
			$banner
				.text(__("No Production Forecast for {0} {1}. Forecast, balance and achievement show —.", [__(d.month), d.year]))
				.show();
		} else {
			$banner.hide();
		}
		this.render_kpis();
		this.render_sections();
		this.render_charts();
		this.scroll_today_pending = true; // open, Refresh, filter change, live update
		this.render_table();
	}

	card(label, value, sub = "", status = "") {
		return `<div class="slprod-card">
			<div class="slprod-card-label">${label}</div>
			<div class="slprod-card-value ${status ? "slprod-" + status : ""}">${value}</div>
			<div class="slprod-card-sub">${sub}</div>
		</div>`;
	}

	render_kpis() {
		const k = this.data.kpis;
		const S = SLProdDashboard;
		const remaining = k.remaining_days
			? __("{0} days left incl. today", [k.remaining_days])
			: __("month ended");
		this.$body.find(".slprod-kpis").html(
			[
				this.card(__("Forecast Kg"), S.kg(k.forecast_kg)),
				this.card(__("Produced Kg (MTD)"), S.kg(k.output_kg)),
				this.card(__("Balance Kg"), S.kg(k.balance_kg)),
				this.card(__("Achievement %"), S.pct(k.achievement_pct), "", S.status(k.achievement_pct)),
				this.card(
					__("Today's Output Kg"),
					k.today_in_month ? S.kg(k.today_kg) : "—",
					k.today_in_month ? frappe.datetime.str_to_user(k.today) : __("today is outside this month")
				),
				this.card(__("Required daily run-rate"), S.kg(k.run_rate_kg), remaining),
			].join("")
		);
	}

	render_sections() {
		const S = SLProdDashboard;
		const html = this.data.sections
			.filter((s) => s.section || s.forecast_kg || s.output_kg)
			.map((s) => {
				const row = (label, value, cls = "") =>
					`<div class="slprod-section-row"><span>${label}</span><span class="${cls}">${value}</span></div>`;
				return `<div class="slprod-card">
					<div class="slprod-card-title">${S.esc(s.label)}</div>
					${row(__("Forecast Kg"), S.kg(this.data.no_forecast ? null : s.forecast_kg))}
					${row(__("Output Kg"), S.kg(s.output_kg))}
					${row(__("Achievement"), S.pct(s.achievement_pct), s.achievement_pct == null ? "" : "slprod-" + S.status(s.achievement_pct))}
					${row(__("Nos: forecast / output"), `${S.num(s.forecast_nos, 0)} / ${S.num(s.output_nos, 0)}`)}
					${row(__("Kg-UOM: forecast / output"), `${S.num(s.forecast_kg_uom)} / ${S.num(s.output_kg_uom)}`)}
				</div>`;
			})
			.join("");
		this.$body.find(".slprod-sections").html(html);
	}

	render_charts() {
		const d = this.data;
		const days = Array.from({ length: d.days_in_month }, (_, i) => String(i + 1));
		const labels = days.map((day) => d.day_labels[day]);
		const daily = days.map((day) => flt(d.totals.day_kg[day], 2));
		const avg = flt(d.kpis.avg_required_kg || 0, 2);

		let running = 0;
		const cumulative = daily.map((v) => flt((running += v), 2));
		const linear = days.map((day) => flt(((d.totals.forecast_kg || 0) * cint(day)) / d.days_in_month, 2));

		const categories = d.categories;
		this.make_chart("daily", {
			type: "axis-mixed",
			data: {
				labels,
				datasets: [
					{ name: __("Output Kg"), type: "bar", values: daily },
					{ name: __("Required Kg/day"), type: "line", values: days.map(() => avg) },
				],
			},
		});
		this.make_chart("cumulative", {
			type: "line",
			data: {
				labels,
				datasets: [
					{ name: __("Cumulative output Kg"), values: cumulative },
					{ name: __("Cumulative forecast Kg"), values: linear },
				],
			},
		});
		this.make_chart("category", {
			type: "bar",
			data: {
				labels: categories.map((c) => c.label),
				datasets: [
					{ name: __("Achievement %"), values: categories.map((c) => flt(c.achievement_pct || 0, 2)) },
				],
			},
		});
		this.color_category_bars(categories);
	}

	color_category_bars(categories) {
		// Frappe Charts colours a dataset, not a bar: paint each bar with its category colour and
		// repaint whenever the chart redraws its SVG (resize, update).
		const el = this.$body.find(".slprod-chart-category").get(0);
		if (!el) return;
		const paint = () => {
			el.querySelectorAll(".dataset-bars .bar").forEach((bar, i) => {
				const colors = SLProdDashboard.CATEGORY_COLORS[(categories[i] || {}).category];
				if (!colors) return;
				bar.style.fill = colors[0];
				bar.style.stroke = colors[1];
				bar.style.strokeWidth = "1.5px";
			});
		};
		paint();
		if (this.category_bar_observer) this.category_bar_observer.disconnect();
		if (window.MutationObserver) {
			this.category_bar_observer = new MutationObserver(paint);
			this.category_bar_observer.observe(el, { childList: true, subtree: true });
		}
	}

	make_chart(key, options) {
		const $el = this.$body.find(`.slprod-chart-${key}`);
		$el.empty();
		this.charts[key] = new frappe.Chart($el.get(0), {
			height: 240,
			axisOptions: { xIsSeries: key !== "category", shortenYAxisNumbers: 1 },
			lineOptions: { hideDots: 1, regionFill: 0 },
			barOptions: { spaceRatio: 0.3 },
			...options,
		});
	}

	table_columns() {
		const d = this.data;
		const cols = [
			{ field: "item_code", label: __("Item") },
			{ field: "item_name", label: __("Description") },
			{ field: "category", label: __("Cat") },
			{ field: "uom", label: __("UOM") },
			{ field: "forecast_qty", label: __("Forecast"), num: 1 },
			{ field: "forecast_kg", label: __("Forecast Kg"), num: 1 },
			{ field: "output_qty", label: __("Output"), num: 1 },
			{ field: "output_kg", label: __("Output Kg"), num: 1 },
		];
		if (this.show_days) {
			// same day columns as the Daily Production Summary report: "1 Dec (UOM)" = output in
			// the item's UOM (yellow), "1 Dec (Kg)" = converted to kg (green, bold)
			for (let day = 1; day <= d.days_in_month; day++) {
				const month = (d.day_labels[String(day)] || "").split("-")[1] || "";
				const today = d.kpis.today_in_month && d.kpis.today_day === day;
				// 0.1.13: days still to come this month are dimmed; today's headers say so
				const future = d.kpis.today_in_month && day > d.kpis.today_day;
				const title = SLProdDashboard.day_title(d.year, d.month_no, day);
				const suffix = today ? ` \u2022 ${__("Today")}` : "";
				cols.push(
					{ field: `day_${day}`, label: `${day} ${month} (${__("UOM")})${suffix}`, num: 1, day, kind: "uom", today, future, title },
					{ field: `day_kg_${day}`, label: `${day} ${month} (${__("Kg")})${suffix}`, num: 1, day, kind: "kg", today, future, title }
				);
			}
		}
		cols.push({ field: "balance_kg", label: __("Balance Kg"), num: 1 });
		cols.push({ field: "achievement_pct", label: "%", num: 1, progress: 1 });
		return cols;
	}

	// 0.1.13: bring today's pair to the left of the Items table's own scroll box, keeping the Item
	// column's width in view before it (the table has no frozen columns). Current month only.
	scroll_to_today($table) {
		const th = $table.find("th.slprod-today").get(0);
		const wrap = $table.closest(".slprod-table-wrap").get(0);
		if (!th || !wrap) return;
		const first = $table.find("th").get(0);
		// measured against the scroll box itself (th is sticky, so its offsetParent is not the box)
		const delta = th.getBoundingClientRect().left - wrap.getBoundingClientRect().left;
		wrap.scrollLeft = Math.max(0, wrap.scrollLeft + delta - (first ? first.offsetWidth : 0));
	}

	static day_title(year, month_no, day) {
		// e.g. "Tuesday, 1 December 2026"
		const date = new Date(year, month_no - 1, day);
		return window.moment ? moment(date).format("dddd, D MMMM YYYY") : date.toDateString();
	}

	static day_class(c) {
		if (!c.kind) return "";
		return [
			`slprod-day-${c.kind}`,
			c.kind === "uom" ? "slprod-day-start" : "",
			c.today ? `slprod-today slprod-today-${c.kind}` : "",
			c.future ? "slprod-future" : "",
		].join(" ");
	}

	render_table() {
		if (!this.data) return;
		const S = SLProdDashboard;
		const cols = this.table_columns();
		let rows = this.data.rows.slice();

		if (this.search) {
			rows = rows.filter((r) =>
				[r.item_code, r.item_name, r.category, r.section].some((v) =>
					(v || "").toLowerCase().includes(this.search)
				)
			);
		}
		if (this.sort.field) {
			const f = this.sort.field;
			const dir = this.sort.dir;
			rows.sort((a, b) => {
				const x = a[f] ?? -Infinity;
				const y = b[f] ?? -Infinity;
				return (x > y ? 1 : x < y ? -1 : 0) * dir;
			});
		}

		const head = cols
			.map((c) => {
				const arrow = this.sort.field === c.field ? (this.sort.dir > 0 ? " ▲" : " ▼") : "";
				const cls = [c.num ? "num" : "", S.day_class(c)].join(" ");
				const title = c.title ? ` title="${S.esc(c.title)}"` : "";
				return `<th class="${cls}" data-field="${c.field}"${title}>${S.esc(c.label)}${arrow}</th>`;
			})
			.join("");

		const body = rows
			.map((r) => {
				const cells = cols.map((c) => {
					const v = r[c.field];
					const cls = [c.num ? "num" : "", S.day_class(c)].join(" ");
					if (c.progress) {
						if (!r.forecast_kg) return `<td class="${cls}"><span class="slprod-flag">—</span></td>`;
						const status = S.status(v);
						const width = Math.max(0, Math.min(100, flt(v)));
						return `<td class="${cls}"><div class="slprod-progress">
							<div class="slprod-progress-track"><div class="slprod-progress-bar slprod-bg-${status}" style="width:${width}%"></div></div>
							<span class="slprod-${status}">${S.num(v, 1)}%</span></div></td>`;
					}
					if (c.num) {
						const decimals = c.field.endsWith("_kg") || c.kind === "kg" || r.uom !== "Nos" ? 2 : 0;
						const text = c.day && !v ? "" : S.num(v || 0, decimals);
						return `<td class="${cls}">${text}</td>`;
					}
					let text = S.esc(v);
					if (c.field === "category" && S.CATEGORY_COLORS[v]) {
						const [bg, fg] = S.CATEGORY_COLORS[v];
						text = `<span class="slprod-pill" style="background:${bg};color:${fg}">${text}</span>`;
					}
					if (c.field === "item_name" && r.no_forecast) {
						text += ` <span class="slprod-flag">(${__("no forecast")})</span>`;
					}
					return `<td class="${cls}">${text}</td>`;
				});
				return `<tr>${cells.join("")}</tr>`;
			})
			.join("");

		const $table = this.$body.find("table.slprod-table");
		$table.html(`<thead><tr>${head}</tr></thead><tbody>${body}</tbody>`);
		if (this.scroll_today_pending) {
			this.scroll_today_pending = false;
			this.scroll_to_today($table);
		}
		$table.find("th").on("click", (e) => {
			const field = $(e.currentTarget).attr("data-field");
			this.sort = { field, dir: this.sort.field === field ? -this.sort.dir : 1 };
			this.render_table();
		});
	}
}
