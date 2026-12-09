# Adjust mode

Post the month's adjusting entries. Run it after the bank accounts are reconciled. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

## What the profile holds

`ENTITY/profile/close-month.json` keeps the standing schedules, in the shape the top of `SCRIPTS/schedules.py` shows: `prepaids`, `deferred_revenue`, `fixed_assets`, recurring `accruals`, the `fx` accounts, the default `accounts`, and `year_start_month`. Account names are the names in the books.

## Steps

1. **Find what is new this month,** and ask before adding it to a schedule:
   - **Prepaid cost:** a bill of the month that covers more than one month (a yearly subscription, insurance, rent in advance). Ask for the period it covers.
   - **Fixed asset:** a bill coded to a fixed asset account, or above the company's limit for assets. Ask for the date it came into use, and the life or rate. Offer the method the company's other assets use.
   - **Deferred revenue:** an invoice of the month for a period after it.
2. **This month's accruals.** A cost of the month with no bill yet: compare the vendors billed in each of the last three months with this month's bills, and list each one missing with its usual amount as read from those bills. The user confirms each amount: never estimate one yourself. Add the standing accruals from the profile.
3. **Unbilled revenue.** Work done in the month and not invoiced by its last day: from `/ar-billing` or the user. Each needs its amount and customer.
4. **Foreign currency.** For each account in `fx`: its foreign balance and its balance in the books' currency at month end, both read from the app. The closing rate comes from the source the profile names, else ask the user for it. Never use a rate from memory.
5. **Compare the books.** For each fixed asset pass `accumulated_in_books`, the depreciation the books hold before this month. The script warns when the schedule and the books disagree: show every warning. The user decides which is right before anything is posted.
6. **Run** `python3 "SCRIPTS/schedules.py" run --in ENTITY/<month>/close/schedules-input.json --out ENTITY/<month>/close/schedules.json`.
7. **Check the journals.** Read the chart of accounts, the lock date and the references of the month's journals in the books. Run `python3 "SCRIPTS/journals.py" check` on `journals` plus `reversals` (the reversals are dated the first day of the next month, so check them without `period`). A reference already in the books means the entry was posted before: leave it out and say so.
8. **Show** each journal: reference, date, lines, total, and the schedule row behind each line (asset, months left, balance still prepaid). Below the company's materiality (saved in the settings by `/bank-and-recon reconcile`), an accrual is offered but not pressed.
9. **Proposal.** Save `ENTITY/<month>/proposals/adjust-<n>.json`, one item per journal and per reversal, `key` `journal:<reference>`. Ask once: "Post these N journals and M reversals?" The user may leave any out.
10. **On yes:** `STATE approve`, then for each item `STATE check`, create the journal (operation: journal), read it back, `STATE executed`. No journal tool: write one import file with `python3 "SCRIPTS/journals.py" csv` and follow "When the app has no tool" in `composio`'s `references/accounting.md`.
11. **Save** new schedule rows in `close-month.json` after the user's yes, so next month includes them.
12. **Status.** Task `close-month.adjust`: `done` when every proposed journal is posted or declined, `pending_approval` while they wait, `blocked` when the books and a schedule disagree and nobody has decided.
