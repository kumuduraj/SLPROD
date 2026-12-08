# SL Production (`slprod`)

Daily production vs sales forecast for Gills — the Frappe/ERPNext v16 replacement for the
Excel "Daily Production Summary Report". Production staff enter what was produced each day;
managers keep one forecast per month; a report and a dashboard show output vs forecast in
kg, per item, section and category.

- Frappe / ERPNext **v16**, Python 3.14. Module: **SL Production**.
- **No core modification.** The only change to a standard DocType (Item) is via Custom Fields
  shipped as fixtures. No Custom DocPerm on any standard DocType.
- Version: see `slprod/__init__.py` (`0.1.15`).

## Install

```bash
# as the bench user, from the bench directory
bench --site <site> backup --with-files
bench get-app git@github.com:kumuduraj/SLPROD.git --branch main
bench --site <site> install-app slprod
bench build --app slprod
# restart the bench's supervisor groups
```

## What it adds

### Item (Custom Fields, fixture `slprod/fixtures/custom_field.json`)
A **Production** section on Item: *Is Production Item*, *Production Section*
(Process Meat / Crumb), *Production Category* (A, B, C, D, EX, NA), *Weight (GMS)*.

Item hook (`slprod/overrides/item.py`): for a production item stocked in **Nos** with a weight,
a **Kg** row is kept in the UOM table with `1 Kg = 1000 / weight` Nos. A production item with
weight 0 saves with an orange warning (not an error).

### DocTypes
| DocType | Purpose |
|---|---|
| **Production Forecast** (`PF-YYYY-MM`, e.g. `PF-2026-01`) | One per month. Rows: item, forecast qty (in the item's UOM), opening qty; kg is calculated. Top-level buttons (managers only): *Get Production Items*, *Upload Forecast* (.xlsx/.csv with columns `item_code, forecast_qty[, opening_qty]`), *Copy from Previous Month*; *Get Production Items* is also under the Items grid. On a new forecast with no Year/Month, each button asks for them first. Year/month cannot change after save; a second forecast for the same month is refused. |
| **Daily Production Entry** (`DPE-YYYY-#####`, submittable) | What was produced on one date (optional section/shift). *Get Items* (top-level and under the Items grid; asks for the date if empty) lists production items in forecast order; Enter/Tab moves to the next qty. Rows with qty 0 are dropped on save. Future dates are refused; an item with Weight (GMS) 0 is refused ("Set Weight (GMS) on Item X first"). Only **submitted** entries count. |
| Production Forecast Item / Daily Production Entry Item | Child tables. |

Both forms open at **full page width** (grid included) and put back the user's own width setting
when you leave them; the saved setting itself is never changed.

Item details on rows (name, section, category, UOM, weight) are **snapshots**: the server pulls
them from Item when a row is added or its item changes, and never again. Changing an Item's
weight later does not rewrite past entries or forecasts.

### Report, dashboard, workspace
- **Daily Production Summary** (Script Report, tree): each **Section is a parent row** carrying
  its totals, items are its children, the **Grand Total** is the last row (kept for export).
  Root rows always stay in the order Process Meat → Crumb → (No Section) → Grand Total; a column
  sort reorders items **inside** their section only, and removing the sort restores the Excel
  order (there is no visible "No" column; the datatable's row counter is enough).
  *Expand All* / *Collapse All* buttons — collapsed shows just the 3 sections + Grand Total.
  **Totals panel** pinned to the bottom of the page (no summary cards): one row per section
  (Process Meat, Crumb, (No Section) only if it has forecast or output) + Grand Total, with
  Forecast Kg, Output Kg, To be Produced Kg, Achievement %, Today Kg, Forecast/Output Nos and
  Forecast/Output (Kg UOM). It follows the report filters, comes from the same server response
  (nothing is re-summed in the browser), collapses to the Grand Total row (chevron, remembered in
  the browser), scrolls sideways on narrow screens and is hidden in print.
  *Show Daily As*: **Qty + Kg** (always the value on opening, whatever was used last or is in the URL; switching afterwards works as usual — `1 Dec (UOM)` / `1 Dec (Kg)` per day, weekday as header
  tooltip), *Default UOM* (only the (UOM) columns) or *Kg* (only the (Kg) columns). Day columns are
  coloured by type on header and cells: (UOM) = output in the item's UOM, yellow; (Kg) = converted
  to kg, green + bold; a 2 px separator starts each day's pair. **Today** (0.1.13, toned down in 0.1.15; only when the
  selected month is the current month): both headers solid Gills red (the skin's `--primary`)
  with white bold text, labels and widths as every other day; the weekday tooltip adds
  "(Today)". The pair is framed with a 2 px red inset frame (left of (UOM), right of (Kg), top on
  the header, bottom on the Grand Total row); its cells keep the normal yellow / green. Days after
  today are at 50 % opacity. On open and after every refresh (Refresh, filter change, live update)
  the grid scrolls sideways so today's pair is the last visible day pair (earlier days to the
  left, later days off to the right); on a phone, where the pair is wider than the space beside
  the frozen column, it is right-aligned so the (Kg) column is fully visible. A legend line above the grid explains this:

  | Colour | Column | Meaning |
  |---|---|---|
  | yellow, normal | `1 Dec (UOM)` | that day's output in the item's own UOM (Nos or Kg) |
  | green, **bold** | `1 Dec (Kg)` | the same output converted to kg: qty × weight (g) / 1000, for any UOM (as in the Excel) |
  | red header, red frame | today's pair | the current day (only when the selected month is the current month) |
  | 50 % opacity | later days | days still to come this month |

  Kg-UOM items show the same number in both columns unless their weight is not 1000 g (7 such
  items, see *Data issues to fix in Item master*). Section and Grand Total rows have no (UOM) day totals
  (mixed UOMs are never added); their (Kg) cells carry the kg totals in the row tint.
  Blank, not zero: total rows leave Weight, Sales Forecast (UOM), Opening (UOM), Total Qty and
  day Qty cells empty (never mixed-UOM sums); item rows show empty cells instead of 0 (Weight is
  always shown, 0 in red = data issue). Nos and Kg-UOM totals have their own columns
  (*Forecast Nos, Output Nos, Forecast (Kg UOM), Output (Kg UOM)*). Colours use theme variables
  only (light/dark): section rows tinted (Process Meat blue, Crumb orange, (No Section) purple,
  Grand Total grey + bold), a 4 px section band on each item's frozen *Item Code* cell, section pill,
  achievement pill (< 50 % red, 50–89 % amber, ≥ 90 % green); section and Grand Total rows keep
  their row tint across the day columns. Item Code and Description are frozen. Excel export
  carries raw values in the displayed order (no formatting markup, empty cells stay empty).
- **Production Dashboard** page (`/desk/production-dashboard`): KPI cards, section cards,
  3 charts, searchable/sortable item table, auto-refresh every 5 minutes. *Show Daily Columns*
  adds the same `1 Dec (UOM)` / `1 Dec (Kg)` day pairs, colours and today treatment as the report
  (red headers, 2 px frame, later days dimmed; when shown / refreshed the table scrolls so today's
  pair is the last visible day pair).
- **Production** workspace + sidebar with 3 number cards (Today's Output Kg, MTD Output Kg,
  MTD Achievement %).

### Change Password (0.1.5)
Production users (Production User / Production Manager, not System Manager) get a
**Change Password** row in the sidebar header menu. It opens Frappe's own `/update-password`
page: old password, new password (password policy applies), confirm; all sessions are logged
out afterwards. Shipped as a `standard_navbar_items` hook with a role `condition`, so it is a
standard Navbar Settings row kept by migrate.

### Own User record (0.1.6)
Frappe lets every user write his own User record. Property Setters (fixture
`slprod/fixtures/property_setter.json`) move **Enabled**, **Module Profile** and **Set New
Password** on User to permlevel 1, which only System Manager holds. A production user can still
edit his name / username / settings in *My Settings*, but changes his password only through
`/update-password` (old password required). Administrator / System Manager are unaffected.

### No password change without the old password (0.1.7)
Frappe's *Change Password* dialog (My Settings > Profile, phone Profile page, User form) asks
only for a new password and calls `frappe.core.doctype.user.user.change_password`. slprod
overrides that method (`override_whitelisted_methods` → `slprod.overrides.user.change_password`):
users without level-1 write on User get *"Use Change Password (/update-password) — your current
password is required."*; System Manager gets Frappe's function unchanged. `slprod_desk_v3.js`
hides the dialog's button in My Settings for users without System Manager. The phone Profile
page's row stays visible (it is a Vue component without a class to target) but is refused.

### Live numbers (0.1.9)
Frappe draws the query report page and a workspace once and keeps them: going back to them inside
the desk (sidebar, shortcut, back button) showed the numbers from the first visit, so a newly
submitted Daily Production Entry seemed missing until the browser was reloaded, and the report
said *"This report was generated X minutes ago"*. Nothing was cached on the server.
`slprod_desk_v3.js` now uses Frappe's public refresh calls (no core change):
- the **Daily Production Summary** is re-run and the **Production** workspace (number cards) is
  reloaded on every return to them;
- submitting / cancelling a Daily Production Entry or saving / deleting a Production Forecast
  sends the realtime event `slprod_production_update` (`slprod.production.notify_change`, after
  commit); every open desk then refreshes the report, the Production workspace or the
  **Production Dashboard** if one of them is on screen.
The *"generated X minutes ago"* line is hidden for this report only.

### Already entered for this date (0.1.11)
Saving a **Daily Production Entry** that contains an item already in a **submitted** entry for the
same Posting Date is refused, with a list of the other entries and their quantities (*Already
entered for this date*). For a genuine further batch, tick **Confirm additional production** and save
again: the entry is saved with an orange *Additional production confirmed* message showing the same
list. Section does not change the rule (it only limits *Get Items*); drafts and cancelled entries
do not count; an amended entry does not see the entry it replaces. The form shows the list while
rows are entered and shows the tick box only when it is needed. The tick is not copied by
Duplicate / Amend.

### Phones (0.1.12)

Below 768 px (phone rules only; desktop is unchanged):

- **Daily Production Summary**: only Item Code is frozen (Description scrolls with the day
  columns, 140 px wide, ellipsis), so the day columns get the rest of the screen. The totals panel
  sits under the grid instead of floating over it and starts collapsed to the Grand Total; the
  *Totals* toggle expands it, and the choice is remembered as before. The legend wraps.
- **Daily Production Entry**: the Items grid shows Item, Qty and Kg only (Item Name, UOM, Weight
  and the row number are in the row edit form; the grid row is held to the screen width). Qty opens the numeric keypad (`inputmode="decimal"`, grid cell and
  row form). The grid pager wraps; Get Items / Add row are 40 px tap targets. The Production
  Forecast grid pager wraps too.
- **Production Dashboard**: 15 px side margins, filters and KPI cards two per row, sections and
  charts full width, the Items table scrolls inside its own box (65 % of the screen height). The
  header button reads "New Entry" (it was an empty square: icon only on phones).
- **Production workspace**: shortcuts are full-width 44 px rows.
- CSS: `public/css/slprod_desk_v7.css` (workspace, DPE / Forecast grids), the dashboard page CSS
  and the report's own style block. Appearance dialog, menu rows and login links: evonav 0.4.2.

### Posting Date in words (0.1.9)
On **Daily Production Entry** the Posting Date shows the picked date in words underneath (e.g.
*Sunday, 6 December 2026*), also in the date prompt of *Get Items*, so a wrong day is easy to spot.

## Calculation rules

Single source: `slprod/api/production.py` → `get_summary(year, month, section, category, item_code)`,
used by the report, the dashboard and the number cards.

- `kg = qty × Weight (GMS) / 1000`, for every UOM (as in the Excel).
- Output = sum of **submitted** Daily Production Entries in the month (drafts and cancelled
  entries are ignored). Opening stock is shown but **not** added to output (as in the Excel).
- `To be produced kg = forecast kg − output kg`; `Achievement % = output kg / forecast kg × 100`.
- Quantities in different UOMs are never added together: totals show **Nos** (Nos items),
  **Kg-UOM** (Kg items, own qty) and **converted kg** (all items) separately.
- Row order: forecast order, then produced items that are not in the forecast (by section,
  item code). Section/category totals group by the Item's Section/Category field.
- A month with **no forecast** still shows output; forecast, balance, run-rate and achievement
  are empty ("—"), never 0 %.
- **Production tile** on `/desk` (`add_to_apps_screen`, logo `/files/gills-icon.png`), opening the
  Production workspace; shown to Production User, Production Manager and System Manager
  (`slprod.api.app.has_app_permission`).
- **Production workspace** (`/desk/production`) at full width (same CSS file, scoped by
  `body[data-route="Workspaces/Production"]`; other workspaces keep Frappe's 900 px column).
  The three number cards share one row from 768 px; the five shortcuts share one row from 1400 px
  and wrap with Frappe's own columns below that.
- **Number cards** (*Today's Output Kg*, *MTD Output Kg*, *MTD Achievement %*): the methods return
  the finished text — full number, 2 decimals, system thousands separator, "43,478.47 kg" /
  "14.49 %". A v16 card shows a string result as-is; a `{value, fieldtype}` result would be
  shortened ("43.480 K") by `frappe.utils.shorten_number`.
- **Sidebar collapse arrow** always visible while the sidebar shows the Production module
  (`public/css/slprod_desk_v7.css` via `app_include_css`; versioned filename because nginx caches
  `/assets` for a year: rename on every change). Ctrl+/ and the remembered state are Frappe's own.
- Dashboard KPIs: *remaining days* includes today; *required run-rate* = to-be-produced kg /
  remaining days; *average required* = forecast kg / days in month. "Today" follows
  System Settings time zone (Asia/Colombo).

## Roles and profiles

| Role | Can do |
|---|---|
| **Production User** | Create/edit/**submit** Daily Production Entries; read forecasts, report, dashboard. Holds **no ERPNext role**: Item details come only through `slprod.api.item` (`item_query`, `get_item_details`), which require access to the slprod doctypes and return production items only. |
| **Production Manager** | Everything above + cancel/amend/delete entries, create/edit forecasts. |
| System Manager | Full access. |

Role Profiles (shipped as fixtures):
- **Production User** = Production User only.
- **Production Manager** = Production Manager + Item Manager (to maintain Item weights/sections).

### How to create a production user
1. *User* → New: email, first name. User Type: **System User**.
2. Set **Role Profile** = *Production User* (or *Production Manager*). Save. Since 0.1.8 slprod
   fills in the rest on save (User validate hook, `slprod.overrides.user.apply_production_defaults`):
   **Module Profile** = *SL Production* (always, if that profile exists on the site),
   **Default App** = *slprod* and **Default Workspace** = *Production* (only when empty). Users
   with System Manager are never touched. The *SL Production* Module Profile itself is site data
   (block every module except SL Production); create it once per site.
3. Nothing else — do not tick extra roles, do not add User Permissions or Custom DocPerms.
4. Optional: System Settings *Allow Login using User Name* lets users sign in with their username.

Hiding ERPNext / Nexus Theme tiles, the sidebar *Apps* row and Help/About/Frappe Support/Reset
Desktop Layout for non–System Managers is configured in **evonav** (Evonav Settings → Role-based
Hide, evonav ≥ 0.2.0), not in slprod.

## Excel import (one-time, idempotent)

Imports sheet `02.12` of the Excel: production fields on Items, forecast `PF-2026-12`, and one
submitted entry per day (remark "Imported from Excel 02.12"). No stock transactions. Items with a
blank weight are created with weight 0 and their daily rows are skipped (listed in the output).
Re-running changes nothing. System Manager only.

```bash
bench --site <site> backup --with-files
bench --site <site> execute slprod.setup.import_excel.run \
  --kwargs "{'path': '/home/rajerp/cc-tmp/Daily_Production_Summary_Report.xlsx', 'dry_run': 1}"
# review the plan, then the same with 'dry_run': 0
bench --site <site> execute slprod.setup.import_excel.verify   # control totals: plain SQL and the report
```

**Replacing the daily entries from a newer copy of the workbook** (0.1.10, `replace_entries=1`): only
the Daily Production Entries are (re)created, one submitted entry per date with output, remark
"Imported from Excel 2026-12-08" (override with `'remark': '...'`). Items and the forecast must
already match the file, and no draft or submitted entry may exist on a date in the file — cancel and
delete those first (as Administrator). Otherwise nothing is written.

```bash
bench --site <site> backup --with-files
bench --site <site> execute slprod.setup.import_excel.run \
  --kwargs "{'path': '/home/rajerp/cc-tmp/Daily_Production_Summary_Report_2026-12-08.xlsx', 'replace_entries': 1, 'dry_run': 1}"
# review, then the same with 'dry_run': 0
```

Control totals (workbook 2026-12-08, `TARGETS` in `import_excel.py`): forecast 299,964.50 kg
(Process Meat 237,496.45 / Crumb 62,468.05), 483,666 Nos; output 01–08 Dec 7,829.83 / 14,147.18 /
11,670.40 / 12,236.82 / 11,722.30 / 9,962.30 / 7,420.55 / 9,039.40 kg (rows 20 / 29 / 27 / 26 / 23 /
22 / 17 / 17) = 84,028.78 kg (Process Meat 71,581.69 / Crumb 12,447.09), 147,109 Nos; achievement
28.01 %. `verify` checks each against plain SQL and against the Daily Production Summary report.
The first workbook's totals (output 01–04 Dec, 43,478.47 kg) are kept as `TARGETS_V1`.

## Tests

Run **only on a test site** (`allow_tests` must stay off on production):

```bash
bench --site slprodtest.local run-tests --app slprod
```

`slprod/tests/test_slprod.py` covers kg conversion, duplicate rows, future dates, zero weight,
forecast naming/uniqueness, weight snapshots, the Item API permission gate, non-production
items, `get_summary` with a mixed Nos/Kg fixture (drafts and cancelled entries excluded) and the
no-forecast month. Tests create their own `SLPT-` records in unused periods (2001, 2099) and
remove them; they refuse to run if those periods already hold data.

## Known limitations

- **Production Users can list Item code + name through the API.** Frappe gives every desk user the
  automatic *Desk User* role, and standard ERPNext grants that role `select` on Item. So a user holding
  only the *Production User* profile can call e.g. `/api/resource/Item` or `frappe.desk.reportview.get`
  and get Item **code and name** back. No other Item fields are returned, Item documents return 403,
  and there is no desk route to the Item list (`Item` is not in the user's `can_read`). This is standard
  ERPNext behaviour; slprod adds no permission on Item and ships no Custom DocPerm.
- **Excel subtotals are not reproduced.** The Excel's SAUSAGE/CRUMB subtotal rows use overlapping
  ranges and add up to more than its TOTAL. slprod's section totals group by the Item's
  *Production Section* field, so they will not match those Excel subtotal rows (the grand total does).
- **Page and report JS are served raw**, not bundled by `bench build` (standard Frappe behaviour for
  page/report scripts). `bench build --app slprod` therefore does not syntax-check them; check with
  `node --check` and a browser after changing them.
- The dashboard month picker is a Month + Year pair (Frappe has no month-only control).
- The report's root-row order is kept by a sort hook in the report JS (tree reports in v16 render the
  standard total row as an ordinary, sortable row, so `add_total_row` is not used).
- Weight is per stock-UOM unit. For Kg-UOM items the weight is expected to be 1000; other values
  scale kg exactly as the Excel did (see data issues).

## Data issues to fix in Item master (as imported, 2026-12-06)

These come from the Excel and are left for the business to correct in Item (as *Production
Manager*). Until fixed, affected items show 0 kg or appear under "(No Section)".

**Missing Weight (GMS) — 33** (daily rows were skipped at import; entries for them are refused):
GFB0057, GFB0063, GFB0064, GFB0065, GFC0046, GFC0064, GFC0110, GFC0255, GFC0262, GFC0263,
GFC0264, GFC0265, GFC0269, GFC0295, GFC0296, GFC0297, GFC0309, GFC0310, GFC0335, GFC0344,
GFC0345, GFC0346, GFC0350, GFC0354, GFC0357, GFC0358, GFF0040, GFV0006, GFV0019, GFV0021,
GFV0030, GFV0035, GFV0036.

**Blank Production Section — 5:** GFC0255, GFC0305, GFC0320, GFC0335, GFC0337.

**Kg-UOM items with weight ≠ 1000 — 7:** GFB0062 (2000), GFC0307 (1500), GFC0339 (1080),
GFC0348 (2000), GFC0349 (1500), GFC0376 (1002), GFV0031 (1200).

## Upgrade

As the bench user (`rajerp`), from `/home/rajerp/GILLSMGT`:

```bash
bench --site dash.gillsinternational.com backup --with-files     # 1. backup, note the paths
git -C apps/slprod pull upstream main                             # 2. code comes from GitHub
bench --site dash.gillsinternational.com migrate                  # 3. migrate
bench build --app slprod                                          # 4. build
sudo supervisorctl restart GILLSMGT-web: GILLSMGT-workers:        # 5. restart (root)
./env/bin/pip check                                               # 6. must be clean; holidays stays 0.105
```

## Deployment rules

For GILLSMGT (dash.gillsinternational.com). These apply to slprod and to the other apps on the
bench (evonav, nexus_theme).

1. **Push before build/restart.** Commit and push to GitHub first; only then build and restart
   dash. Even a small fix found while testing goes through commit + push before the site runs
   it (lesson from Phase 4.9).
2. **Backup in the same step as every migrate**, including "no-op" re-syncs:
   `bench --site <site> backup --with-files` immediately followed by `migrate`.
3. **Passwords never as command-line arguments** (not to `printf`, `curl`, `bench execute`, ...):
   command lines end up in shell history, process lists and session transcripts. Generate them
   inside bench code or read them from a `chmod 600` file owned by `rajerp`, and never print
   them (lesson from Phase 4.9: an initial password was passed as a `printf` argument in a
   login test and had to be rotated).
4. Every bench / git / pip command runs as `rajerp`; only `supervisorctl` and nginx run as root.
5. Changed static assets get a new file name (nginx caches `/assets` for a year).

## Development

Formatting/linting via `pre-commit` (ruff, eslint, prettier, pyupgrade):
`cd apps/slprod && pre-commit install`.

## License

MIT
