# Post mode

Post the approved month's payroll journal to the accounting app and give the bank payout list. `STATE` is `python3 "SCRIPTS/finance_state.py"`. The steps for proposals and approvals are in `setup`'s `references/state.md`.

Read `ENTITY/<month>/payroll/result.json`. Not there, or the pay sheet was not approved: run `run` mode first.

1. **Resume first.** Look in `ENTITY/<month>/proposals/` for a proposal with the item `journal:PAYROLL-<month>` that the user approved (`STATE status` lists it under `unfinished` when its write stopped). When there is one, run `STATE check` on it:
   - `already_executed`: the journal is in the books (`ref`). Go to step 5: only the history or the payout list can be missing.
   - `ok`: the yes is recorded. Go to step 4 from `STATE check` on, and finish that write. Do not run step 2: a journal in the books with this reference is this one.
   - No such proposal: go on with step 2.
2. **Check the journal.** Read the chart of accounts and the books' lock date. Write `{"journals": [<result.journal>], "accounts": [<chart names>], "period": "<month>", "lock_date": "<date>", "posted_references": [<references of the month's journals in the books>]}` and run `python3 "SCRIPTS/journals.py" check --in <file>`. Any problem: stop and show it. A journal with this reference that no proposal of this month wrote was posted another way: show it and stop. An account that is not in the chart is fixed in `ENTITY/profile/payroll.json`, never by creating an account without asking.
3. **Proposal.** Save `ENTITY/<month>/proposals/payroll-<n>.json` with one item: `key` `journal:PAYROLL-<month>`, `action` `create_journal`, `payload` the journal. Show the journal lines and ask: "Post the payroll journal for <month> to <the app>?"
4. **On yes:** `STATE approve`, then `STATE check`. Its `progress` tells where an earlier run stopped:
   - It holds an id (`ref`): the journal is in the app. Do not create one.
   - `started` with no id: the create may have reached the app. Look there for a journal with the reference `PAYROLL-<month>` first; when it is there, `STATE step --step created --ref <its id>` and do not create one.
   - Nothing: `STATE step --step started`, create the journal from the `payload` that `check` printed (operation: journal, in `composio`'s `references/accounting.md`), then `STATE step --step created --ref <the app's id>`.
   Read the journal back: its lines must equal the approved `payload`, and `result.json`'s journal must equal it too. A difference is shown to the user and nothing more is saved. Then `STATE executed`. No journal tool: follow "When the app has no tool" there.
5. **Save the month:** `python3 "SCRIPTS/payroll.py" record --in ENTITY/<month>/payroll/result.json --history ENTITY/payroll/history.json`. It adds the result's `month_entry` under the month. Running it again changes nothing. A month already there with other figures is refused: add `--replace` only when the user says this run replaces the earlier one.
6. **Payout list:** `python3 "SCRIPTS/payroll.py" record --in ENTITY/<month>/payroll/result.json --csv ENTITY/<month>/payroll/payout.csv`, and show it (employee id, name, amount, reference). Running it again writes the same file. This plugin never moves money: the user pays from the bank. Bank details are never in the file: the user's bank already holds them.
7. **Tell the user what follows:** the salary payments are matched to the bank lines by their reference in `/bank-and-recon code`. Tax withheld, professional tax and statutory dues are paid on their due dates: `/tax-compliance tds` and `/close-month calendar`.
8. **Status.** Task `payroll.post`: `done` when the journal is in the books, the month is in the history and the payout list is made, `pending_approval` while the journal waits for the user's yes.
