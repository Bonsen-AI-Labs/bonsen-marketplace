# Statements mode

**Goal:** statements for a period that balance and agree with the app. Period: the one given, else the month that just ended; quarters and years work the same way.

1. **Two trial balances,** one call each: at the period's last day (`closing`) and the day before its first day (`opening`). Prove each call honoured its date (ground-rules' app file says how). Read the chart for each account's type.
2. **Input** `statements-input.json`: per account `name`, `type` (the app's own; an unknown type is mapped once in the profile's `type_map` after asking), `opening`, `closing` (debit positive), `non_cash` for depreciation and amortisation, `group` when the profile groups accounts. Profit and loss accounts count from the start of the financial year.
3. **Purchases with no payment.** When a fixed asset, long-term loan or equity account moved, read its entries; each with no bank line goes in `non_cash_items` (description, amount, asset, funded_by), then set `non_cash_reviewed: true`. Not read: leave it out and the script reports it.
4. Run `python3 "SCRIPTS/reporting.py" statements --in … --out statements.json`. Each line in `problems` means the input is wrong: fix it and run again. Never show statements with a problem.
5. **Tie to the app:** net profit and total assets against the app's own reports. Explain any difference before use.
6. Show four tabs (profit and loss with margins, balance sheet, cash flow, ratios), then three lines on what stands out.

Task `reporting.statements`: `done` when there is no problem and it ties to the app.

## Flux

1. Each profit and loss account's period amount from this period's `statements.json` and the one to compare with (default last month; same month last year on request; run statements first when missing), plus the budget from `ENTITY/budget/<year>.json` when it has the month. Thresholds from the profile's `flux`, else the company's materiality and 10 percent (say so).
2. Run `reporting.py flux` with the rows. For each account in `to_explain`, read its transactions for both periods (the other party and amount), pass them as `detail`, and run again with `--out flux.json`.
3. One line per change from its drivers: who, what, how much. Changes the transactions do not explain are questions; save the answers in `flux-notes.json` marked as the user's. A change that looks like an error (wrong account, wrong month, a duplicate) is said so, with the fix proposed through the skill that owns it.
4. Show account, current, prior, change, percent, budget and variance, explanation; flagged rows first. Balance sheet movements on request, largest first.

Task `reporting.flux`: `done` when each account in `to_explain` has an explanation.
