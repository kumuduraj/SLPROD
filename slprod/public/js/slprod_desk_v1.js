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
