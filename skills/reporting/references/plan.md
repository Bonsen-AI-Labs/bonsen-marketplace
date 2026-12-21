# Budget, forecast, cash and pack

Each result is saved with its assumptions, so the next run starts from them.

## Budget

One amount per profit and loss account per month of the year, in `ENTITY/budget/<year>.json` (`{"months": {"<YYYY-MM>": {"<account>": <amount>}}}`). Start from the user's sheet (read with a tool, never retyped), a forecast they then change, or last year's actuals. Totals are the sheet's own formulas. Save only on a yes; later changes go in `changes` with date and reason, and the first version stays as `original`. Actual against budget is `flux`.

## Forecast

1. History: each profit and loss account for the last 6 to 12 closed months from their `statements.json`.
2. Rules per line from the profile's `forecast` (shape in the script header); no rule means the last-3-month average. Propose a rule where the history shows one clearly, and ask before saving it.
3. Known changes the history cannot know (hires, leavers, customers won or lost, prices, contracts ending, schedules ending, pay changes) go in `known` with month, amount and note.
4. Run `python3 "SCRIPTS/reporting.py" forecast --in … --out forecast.json`. Show the months with the `assumptions` and `known_changes` beside them, never without. A low or high case changes rules or known changes and runs again; never scale a result yourself.

## Cash

Thirteen weeks from today. Opening cash: bank balances in the books, with each account's last reconciled date. In: open invoices by due date, moved by the customer's usual delay when the profile has one; ask which overdue ones will really come. Out: unpaid bills by pay-by date (`/ap-bills pay`), payroll from the last result, fixed payments from the profile, taxes on their dates with amounts from `/close-month taxes`, and one-offs the user names. Run `reporting.py cash13 --in … --out cash13.json` with `minimum_cash`. Show the weeks, the lowest week, weeks below the minimum, the first below zero, and what falls after the window. When short, show which payments could move and which invoices to chase, without choosing.

## Pack

The monthly report a founder or board reads in five minutes, built only from saved results; a missing part is listed as "not done" with the mode that makes it. Order: headline (revenue, profit, cash, each with its change); profit and loss against prior period and budget, and year to date; what changed and why (from flux, with "management's explanation" where the user gave it); cash and runway; what customers owe by age and what the company owes overdue; compliance filed, overdue and due next; the close status; decisions needed. Check the headline figures against the files before showing. Send only on a yes, to the pack's addresses in the profile.
