# Budget, forecast and cash

Three modes that look ahead. Each one saves its assumptions with its result, so the next run starts from them.

## Budget

A budget is one amount per profit and loss account per month of the financial year, in `ENTITY/budget/<year>.json`: `{"months": {"<YYYY-MM>": {"<account>": <amount>}}}`.

1. **Start from** what the user has: their own sheet (read it with the spreadsheet tool, never retype it), or a forecast (below) for the year that the user then changes, or last year's actual amounts.
2. **Show** the year as a table, months across. Totals are the sheet's own formulas, never typed in.
3. **Save** only on the user's yes. A later change is saved with its date and reason in the file's `changes` list: the budget the year started with is kept as `original`.
4. Actual against budget is `flux` mode.

## Forecast

1. **History.** The period amounts of each profit and loss account for the last 6 to 12 closed months, from each month's `reports/statements.json`. A month with no file: run statements mode for it.
2. **Rules** per line from `ENTITY/profile/reporting-fpa.json` → `forecast`: `default`, `lines` and `types`, in the shape the top of `SCRIPTS/reporting.py` shows. No rule for a line: the default (average of the last 3 months). Propose a rule where the history shows one clearly (a fixed rent, a cost that follows sales) and ask before saving it.
3. **Known changes.** Ask once for what the history cannot know: a hire or a leaver, a new or lost customer, a price change, a contract that ends. Add what the other skills already hold: a schedule that ends (`/close-month adjust`), a pay change in the payroll profile. Each goes in `known` with its month, amount and a note.
4. **Run** `python3 "SCRIPTS/reporting.py" forecast --in <input> --out ENTITY/<month>/reports/forecast.json`.
5. **Show** the months with income, cost and profit, then the `assumptions` and `known_changes` as a second tab. A forecast is never shown without its assumptions.
6. **Scenarios.** For a low or a high case, change the rules or the known changes the user names, run again, and show the cases side by side. Never scale a result yourself.

## Cash

Cash week by week for the next 13 weeks.

1. **Opening cash:** the bank balances in the books today. Say the date each account was last reconciled.
2. **Money in:** each open invoice with the date it is expected: its due date, moved by the customer's usual delay when `reporting-fpa.json` has one (`receivable_delay_days`). Overdue invoices fall in the first week: ask the user which of them will really come.
3. **Money out:** the unpaid bills by their pay-by date, from `/ap-payments plan`.
4. **Recurring:** payroll (net pay and pay day from the last payroll result), rent and other fixed payments from the profile, and each tax payment on its date from `/close-month calendar` with its amount from the tax modes.
5. **One-off:** ask for anything large and known (an asset to buy, a loan instalment, owner money in or out).
6. **Run** `python3 "SCRIPTS/reporting.py" cash13 --in <input> --out ENTITY/<month>/reports/cash13.json`, with `minimum_cash` from the profile.
7. **Show** the weeks: opening, in, out, closing, and the items of each week on request. Then: the lowest week, every week below the minimum, the first week below zero if any, and what falls after the window. When a week is below the minimum, show which payments could move and which invoices to chase, without choosing for the user.
