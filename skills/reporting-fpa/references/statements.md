# Statements mode

Profit and loss, balance sheet, cash flow and ratios for one period, from two trial balances. Period: the month the user gave, else the month that just ended. A quarter or a year works the same way.

1. **Read two trial balances,** one call at a time: at the last day of the period (`closing`), and at the day before its first day (`opening`). Prove each call honoured its date, as `composio`'s `references/accounting.md` says. Read the chart of accounts for each account's type.
2. **Build the input** `ENTITY/<month>/reports/statements-input.json`: one row per account with `name`, `type`, `opening`, `closing`, debit-positive.
   - A profit and loss account counts from the start of the financial year. When the period starts the year, its `opening` is 0, and the balance sheet openings come from the last day of the year before.
   - `type` is the app's own account type. A type the script does not know is mapped once in `ENTITY/profile/reporting-fpa.json` → `type_map`, after asking the user.
   - `non_cash: true` for an expense with no payment (depreciation, amortisation), from the profile's list.
   - `group` when the profile groups accounts for the report.
   - **Purchases with no payment.** Two trial balances cannot tell an asset paid from the bank from one a lender, a supplier or new capital paid for. When a fixed asset, long-term loan or equity account moved in the period, read its entries from the app. Give each entry with no bank line as `non_cash_items` (`description`, `amount`, `asset`, `funded_by`), then set `non_cash_reviewed: true`. Not read: leave it out, and the script reports a problem in place of unproven investing and financing totals.
   Copy the balances from the report with a script or the spreadsheet tool. Never retype them.
3. **Run** `python3 "SCRIPTS/reporting.py" statements --in <input> --out ENTITY/<month>/reports/statements.json`.
4. **Stop on a problem.** Each line in `problems` means the input is wrong (a trial balance that does not balance, a missing account or opening balance). Find it and run again. Never show statements that have a problem.
5. **Tie to the app.** Compare the script's net profit for the period, and its total assets, with the app's own profit and loss and balance sheet reports when it has them. A difference is shown and explained before the statements are used.
6. **Show** in the format `review.format` says, four tabs: profit and loss (period and year to date, with margins), balance sheet (opening and closing), cash flow, ratios. Use the labels in the result.
7. **Say in three lines** what stands out: profit against the last period, cash and its change, and the one ratio that moved most. Figures from the result only.
8. **Status.** Task `reporting-fpa.statements`, `done` when the statements have no problem and tie to the app.
