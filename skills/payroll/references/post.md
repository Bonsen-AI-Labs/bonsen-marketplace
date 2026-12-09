# Post mode

Post the approved month's payroll journal to the accounting app and give the bank payout list. `STATE` is `python3 "SCRIPTS/finance_state.py"`. The steps for proposals and approvals are in `setup`'s `references/state.md`.

Read `ENTITY/<month>/payroll/result.json`. Not there, or the pay sheet was not approved: run `run` mode first.

1. **Check the journal.** Read the chart of accounts and the books' lock date. Write `{"journals": [<result.journal>], "accounts": [<chart names>], "period": "<month>", "lock_date": "<date>", "posted_references": [<references of the month's journals in the books>]}` and run `python3 "SCRIPTS/journals.py" check --in <file>`. Any problem: stop and show it. An account that is not in the chart is fixed in `ENTITY/profile/payroll.json`, never by creating an account without asking.
2. **Proposal.** Save `ENTITY/<month>/proposals/payroll-<n>.json` with one item: `key` `journal:PAYROLL-<month>`, `action` `create_journal`, `payload` the journal. Show the journal lines and ask: "Post the payroll journal for <month> to <the app>?"
3. **On yes:** `STATE approve`, then `STATE check`, then create the journal (operation: journal, in `composio`'s `references/accounting.md`), read it back, then `STATE executed`. No journal tool: follow "When the app has no tool" there.
4. **Save the month** into `ENTITY/payroll/history.json`: add the result's `month_entry` under the month. Never add a month twice: when it is already there, replace it only if the user says this run replaces the earlier one.
5. **Payout list.** From `payments` in the result, write `ENTITY/<month>/payroll/payout.csv` (employee id, name, amount, reference) and show it. This plugin never moves money: the user pays from the bank. Bank details are never in the file: the user's bank already holds them.
6. **Tell the user what follows:** the salary payments are matched to the bank lines by their reference in `/bank-and-recon code`. Tax withheld, professional tax and statutory dues are paid on their due dates: `/tax-compliance tds` and `/close-month calendar`.
7. **Status.** Task `payroll.post`: `done` when the journal is in the books and the payout list is made, `pending_approval` while the journal waits for the user's yes.
