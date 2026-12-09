---
name: tax-compliance
description: Tax work of a company, from its books. Tax withheld on vendor payments and salaries (TDS) with the monthly deposit figures and quarterly statement data. Input tax credit matched to the tax portal, and the indirect tax (GST or VAT) return figures with cash to pay. Income tax estimate and advance tax instalments. Use when the user asks about TDS, tax withheld, a challan or deposit, GST, input credit, GSTR or a VAT return, advance tax, or income tax for the year.
---

One workflow, four modes. Pick the mode from what the user asked, read its file, and follow it. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `tds` | work out or deposit tax withheld, or prepare the quarterly statement | `REFS/tds.md` |
| `gst-match` | match input tax credit to the tax portal | `REFS/gst-match.md` |
| `gst-returns` | work out the month's or quarter's indirect tax return | `REFS/gst-returns.md` |
| `income-tax` | estimate the year's income tax or the next advance tax instalment | `REFS/income-tax.md` |

Due dates for all of these are in `/close-month calendar`.

## Every run

1. Follow the `composio` skill for every app call, and its `references/accounting.md` for the accounting app.
2. **Entity.** `ENTITY` is the folder of the company this run is for, `.finance/<entity>/`. Find it as `setup`'s `references/state.md` says. No entity yet: tell the user to run `/setup` and stop.
3. **Tax tables.** Rates, codes, thresholds and dates come from a table, never from memory: the company's own in `ENTITY/profile/tax-compliance.json` when it has one, else the country pack `SCRIPTS/<country, lower case>_<topic>.json` for `compliance.country` in the settings. No table for the country: stop and tell the user which table is needed. Every report names the table's `as_of` date. The first time a pack is used for a company, tell the user it comes from secondary sources and must be confirmed against the official notification, and save their confirmation with the date in `ENTITY/profile/tax-compliance.md`.
4. **Company rules.** Read `ENTITY/profile/tax-compliance.md`: registrations, certificates, positions the company takes. A company rule never overrides a "Never" rule or a check a script makes.
5. **No arithmetic by the model.** The scripts work out every tax figure.
6. **What a person must do.** This plugin never logs in to a tax portal, files a return, or pays a tax. It gives the figures and the data to file with, and records the payment in the books after the user's yes. Say this once, at the end of the run, with what the person must do and by when.
7. **Review means a person decides.** A row a script marks `review` (a payment abroad, a missing tax id, a threshold just passed) is never settled by the model. Show it with the reason and ask.
8. **Status.** `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`.
