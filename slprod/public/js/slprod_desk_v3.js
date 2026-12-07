// slprod desk script (app_include_js). Versioned filename: nginx caches /assets for a year.

// slprod 0.1.7: hide the new-password-only "Change Password" button in My Settings > Profile for
// users without System Manager. They use the "Change Password" entry in the sidebar header menu
// (/update-password, old password required). The server refuses the call anyway
// (slprod.overrides.user.change_password); this only removes the dead button.
(function () {
	const STYLE_ID = "slprod-hide-dialog-password";
	function apply() {
		const roles = (window.frappe && frappe.boot && frappe.boot.user && frappe.boot.user.roles) || [];
		if (!roles.length || roles.includes("System Manager") || document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = ".modal .change-password-btn { display: none !important; }";
		document.head.appendChild(style);
	}
	apply();
	$(document).on("app_ready", apply);
})();

// slprod 0.1.9: live production numbers. Frappe draws the query report page and a workspace once
// and keeps them: going back to them inside the desk (sidebar, shortcut, back button) shows the
// numbers from the first visit, and the report later says "This report was generated X minutes
// ago". slprod uses Frappe's public refresh calls (no core change) to:
// - re-run the Daily Production Summary and reload the Production workspace (number cards) on
//   every return to them;
// - refresh whichever of the report, the workspace or the Production Dashboard is on screen when a
//   Daily Production Entry is submitted / cancelled or a Production Forecast changes (realtime
//   event "slprod_production_update", sent by slprod.production.notify_change).
(function () {
	const REPORT = "Daily Production Summary";
	const WORKSPACE = "Production";
	const DASHBOARD = "production-dashboard";
	const EVENT = "slprod_production_update";
	let last_route = "";
	let last_workspace = null;

	const is_report_route = (route) => route[0] === "query-report" && route[1] === REPORT;
	const report_loaded = () => window.frappe.query_report && frappe.query_report.report_name === REPORT;
	// the route must say so too: while another page's script is still loading, the container
	// still holds the workspace
	const workspace_on_screen = () =>
		(frappe.get_route() || [])[0] === "Workspaces" &&
		frappe.workspace &&
		frappe.workspace.wrapper &&
		frappe.container &&
		frappe.container.page === frappe.workspace.wrapper.get(0) &&
		frappe.workspace._page &&
		frappe.workspace._page.name === WORKSPACE;
	// frappe.get_route_str() throws while the router has no route yet (desk start-up)
	const route_str = () => (frappe.get_route() || []).join("/");
	const dashboard_on_screen = () => route_str() === DASHBOARD;

	function refresh_report() {
		if (is_report_route(frappe.get_route()) && report_loaded()) frappe.query_report.refresh();
	}
	function reload_workspace() {
		if (workspace_on_screen()) frappe.workspace.reload();
	}
	function refresh_dashboard() {
		const wrapper = frappe.pages && frappe.pages[DASHBOARD];
		if (dashboard_on_screen() && wrapper && wrapper.slprod_dashboard) wrapper.slprod_dashboard.refresh();
	}

	function on_route_change() {
		const route = frappe.get_route() || [];
		const current = route_str();
		const returning = current !== last_route;
		// The router draws the page first and fires "change" after; QueryReport.load() runs a
		// moment later. A report that is still loaded here is not re-run by Frappe (same report),
		// so re-run it; a different report is loaded and run by Frappe itself.
		if (returning && is_report_route(route) && report_loaded()) setTimeout(refresh_report, 0);
		// Workspace.show() returns early when the page it shows is the one it showed last.
		if (returning && workspace_on_screen() && last_workspace === WORKSPACE) setTimeout(reload_workspace, 0);
		last_route = current;
		if (frappe.workspace && frappe.workspace._page) last_workspace = frappe.workspace._page.name;
	}

	function setup() {
		if (window.__slprod_live_numbers || !frappe.router || !frappe.realtime) return;
		last_route = route_str();
		if (frappe.workspace && frappe.workspace._page) last_workspace = frappe.workspace._page.name;
		frappe.router.on("change", on_route_change);
		frappe.realtime.on(EVENT, () => {
			refresh_report();
			reload_workspace();
			refresh_dashboard();
		});
		window.__slprod_live_numbers = true;
	}
	$(document).on("app_ready", setup);
})();
