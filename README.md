### SL Production

Daily production vs sales forecast dashboard

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch main
bench install-app slprod
```

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/slprod
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit

## Known limitations

- **Production Users can list Item code + name through the API.** Frappe gives every desk user the
  automatic *Desk User* role, and standard ERPNext grants that role `select` on Item. So a user holding
  only the *Production User* profile can call e.g. `/api/resource/Item` or `frappe.desk.reportview.get`
  and get Item **code and name** back. No other Item fields are returned, Item documents return 403,
  and there is no desk route to the Item list (`Item` is not in the user's `can_read`). This is standard
  ERPNext behaviour; slprod adds no permission on Item and ships no Custom DocPerm.
