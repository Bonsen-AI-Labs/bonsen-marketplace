# Adjust mode

**Goal:** the month's recurring and adjusting journals posted once each, after the bank accounts are reconciled, on the user's yes.

## Recurring journals

Some journals repeat each month with the same lines, for example salaries booked by journal when payroll runs outside this plugin. `close-month.json` → `recurring` names them (reference pattern, lines, end date). Propose this month's copy from the last posted one, lines unchanged, and list what can change them (a joiner or leaver, unpaid leave, a pay change): ask about each before proposing. A repeat shows its precedent in one line; a new one shows its debit and credit lines. When payroll runs here, salaries come from `/payroll post`, never from here.

## Schedules

1. **What is new,** asked before it joins a schedule: a bill covering more than one month (prepaid; ask its period); a fixed asset (a bill coded to an asset account or above the company's limit; ask the in-use date and the life or rate, and offer the method the other assets use); an invoice for a later period (deferred revenue).
2. **Accruals:** vendors billed in each of the last three months with no bill this month, each with its usual amount read from those bills; the user confirms each amount. Add the standing accruals.
3. **Unbilled revenue:** work done and not invoiced, with amount and customer, from `/ar-billing` or the user.
4. **Currency:** for each account in `fx`, its foreign and book balances from the app and the closing rate from the source the profile names, else from the user. Never a rate from memory.
5. **Books first.** Pass each asset's `accumulated_in_books`. Every warning that schedule and books disagree is decided by the user before anything is posted. An asset with no depreciation in the books is a finding to show.
6. Run `python3 "SCRIPTS/schedules.py" run --in ENTITY/<month>/close/schedules-input.json --out ENTITY/<month>/close/schedules.json`.

## Post

1. With the chart, lock date and the month's journal references from the books, run `python3 "SCRIPTS/journals.py" check` on the journals (and on the reversals, dated the next month, without `period`). A reference already in the books was posted before: leave it out and say so.
2. Show each journal with the schedule row behind each line. Below the company's materiality, an accrual is offered, not pressed.
3. `proposals/adjust-<n>.json`, one item per journal and reversal, key `journal:<reference>`. Ask once; the user may leave any out. On yes: approve, then per item check, create (no journal tool: `journals.py csv` writes one import file), read back, executed.
4. Save new schedule rows in `close-month.json` after the yes, so next month has them.

Task `close-month.adjust`: `done` when every proposed journal is posted or declined, `blocked` while a books-versus-schedule difference waits for a decision.
