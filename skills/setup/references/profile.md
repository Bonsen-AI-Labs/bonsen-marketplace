# Company profile

Every company does the same task its own way: who is billed and at what rate, which invoices are personal, how unpaid leave cuts pay, when a vendor is paid. Those rules never go in this plugin. They live with the company, in `ENTITY/profile/`, and every skill reads them at the start of a run.

| File | Holds | Read by |
| --- | --- | --- |
| `ENTITY/profile/<skill>.md` | Rules and methods in plain words: what to do, in what order, the exceptions, where each input comes from | The model |
| `ENTITY/profile/<skill>.json` | Values a script calculates with: rates, limits, tables, options. Also lists the app has no field for | Scripts |

One file pair per workflow skill:

| Skill | Its profile typically holds |
| --- | --- |
| `ap-bills` | Which invoices are personal, each vendor's account, kind of payment for tax withheld, lower-rate certificates, the expense policy |
| `ap-payments` | Payment days, small suppliers, holds, cash to keep, who approves above what amount |
| `ar-billing` | Customers, rates, how billable quantities are found, numbering, invoice wording, reminder stages, how receipts are booked |
| `payroll` | Employees and pay, the leave and tax method, statutory deductions, accounts, where each month's inputs come from |
| `bank-and-recon` | Coding rules, accounts, materiality |
| `tax-compliance` | Registrations, the company's own tax tables, positions it takes, confirmed pack dates |
| `close-month` | Prepaid, fixed asset and accrual schedules, tasks skipped or added, the binder folder |
| `reporting-fpa` | Thresholds, account groups, forecast rules, who gets the pack | Settings that connect apps stay in `ENTITY/settings.json`.

## What goes where

- **A rule or a method** ("travel invoices are personal unless they name the company", "bill hours from the timesheet, one line per person") goes in the `.md`, one rule per line, with the date and who said it.
- **A number a calculation uses** (a rate, a limit, a percentage, a rounding rule, a day count) goes in the `.json`, never only in the `.md`. The model never does the arithmetic: it passes the `.json` to the skill's script. A method the scripts can't follow yet is written in the `.md` with the line `Not automated: calculate by hand`, and the skill tells the user so instead of calculating.
- **Records the accounting app already holds** (vendors, customers, items, tax rates) are not copied: save only the id or name that finds them.
- **Secrets** (passwords, keys, full bank account or card numbers, identity numbers) are never saved. Keep the last four digits at most. One exception: the payment details a seller prints on its own invoices may be saved in `ar-billing.json`, because every invoice it sends already shows them.

## Order of authority

What the user says in this conversation, then the profile, then the skill's default. A profile never overrides a skill's "Never" rules, the user's yes before a write, or a check a script makes.

## Saving a rule

When the user states a lasting rule, or asks to save one: show the line as it will be saved and the file it goes in, and save it on yes. Replace the older line when the new rule changes it; don't keep both.

## Bringing in what the user already has

The user can give their method in any form: a document, a spreadsheet, another tool's instructions or skill file, a notes page, a screenshot, or by answering questions. Read it and sort every statement in it into the four kinds above. Then show one table (statement, kind, where it will be saved) plus anything unclear as questions, and save on yes. Never save it whole, and never drop a statement silently. From then on the user gives only what changes each time (this month's hours, leave days, a screenshot of the work done), in whatever form suits them.

## Privacy

A profile is the company's private data. It stays in the user's working folder. Never copy any part of it into this plugin, an issue, or a pull request, and never send it to an app other than the ones the user chose.
