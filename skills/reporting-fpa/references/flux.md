# Flux mode

Find what changed against another period and against the budget, and explain each change that matters.

1. **Amounts.** Take each profit and loss account's period amount from `ENTITY/<month>/reports/statements.json` for the current period, and from the same file of the period to compare with (default: the month before; the user may ask for the same month last year). A file that is missing: run statements mode for that period first. `budget` comes from `ENTITY/budget/<year>.json` when it has the month.
2. **Thresholds** from `ENTITY/profile/reporting-fpa.json` → `flux` (`amount` and `percent`). None saved: use the company's materiality from the settings as the amount and 10 as the percent, and say so.
3. **First run:** `python3 "SCRIPTS/reporting.py" flux --in <input>` with the rows only. `to_explain` lists the accounts that need an explanation.
4. **Drivers.** For each account in `to_explain`, read its transactions for both periods from the app (one account at a time): the other party (vendor, customer, employee) and the amount. Pass them as `detail` and run again with `--out ENTITY/<month>/reports/flux.json`. The script returns the parties behind the change.
5. **Explain each one in one line,** from its drivers: who, what, how much. Examples of the form: "New vendor <name>: <amount>." "<name> billed twice this month, once last month." "No bill from <name> this month." Then:
   - A change the transactions explain is written as fact.
   - A change they do not explain (a price, a timing, a one-off) is a question for the user. Save the answer with the account and the month in `ENTITY/<month>/reports/flux-notes.json`, marked as the user's explanation.
   - A change that looks like an error (a cost in the wrong account, a bill in the wrong month, a duplicate) is said so, with the fix proposed through the skill that owns it.
6. **Show** the table: account, current, prior, change, percent, good or bad, budget and variance when there is one, explanation. Flagged rows first. Then the totals from the result.
7. **Balance sheet.** On request, the same for balance sheet accounts: opening against closing, largest changes first, each named by what moved it.
8. **Status.** Task `reporting-fpa.flux`: `done` when every account in `to_explain` has an explanation, `in_progress` with the count that waits for the user.
