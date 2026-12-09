# Binder mode

Put the month's working papers in one place, so a reviewer or an auditor can follow every balance to its support. Nothing is worked out here: every paper is a file another mode already saved.

1. **Collect** from `ENTITY/<month>/`:
   - `close.json`: the task list and status.
   - `approvals.jsonl` and `proposals/`: who approved what, when, and what was written.
   - `bank/`: each account's reconciliation, with its open items.
   - `payables/`: the bills of the month, the payment plan.
   - `receivables/`: invoices issued, the aging, receipts matched.
   - `payroll/`: the pay sheet totals. The per-employee rows go in only when the user says so.
   - `tax/`: tax withheld, the credit match, the return figures, the income tax estimate.
   - `close/`: the schedules and the adjusting journals.
   - `reports/`: the statements and the explanations of changes.
2. **Index.** Write one page: the month, the entity, the date, then a row per paper: what it is, the balance it supports, its file, and whether it is complete. A paper that is missing is listed as missing, never left out.
3. **Tie-out.** For each balance sheet account in the statements, name the paper that supports its balance. List the accounts with no support: they are the open points of the close.
4. **Show** the index. Upload the binder to the storage app only on the user's yes, to the folder `close-month.md` names (ask the first time and save it). Never overwrite a binder: a second one for the same month gets a version number.
5. **Status.** Task `close-month.binder`, `done` when the index is made and no required paper is missing.
