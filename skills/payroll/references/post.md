# Post mode

**Goal:** the approved payroll journal in the books once, the month saved in the history, and the payout list made.

1. **Resume first.** A proposal in `ENTITY/<month>/proposals/` with item `journal:PAYROLL-<month>`: run `STATE check` on it.
   - `already_executed`: the journal is in the books. Run it again with `--save ENTITY/<month>/payroll/posted.json` and go to step 5. No `payload` printed: the proposal changed after the write; stop and tell the user.
   - `ok`: the yes is recorded; finish the write at step 4.
   - None: go on.
2. **Check the journal.** With the chart of accounts, the lock date and the month's journal references from the books, run `python3 "SCRIPTS/journals.py" check` on `result.posting.journal`. A problem stops the run. An account not in the chart is fixed in the payroll profile, never by creating one without asking. A journal with this reference that no proposal wrote: show it and stop.
3. **Proposal.** `proposals/payroll-<n>.json`, one item, key `journal:PAYROLL-<month>`, action `create_journal`, payload the whole `posting` (journal, payment per employee, history line): the yes covers all three. Show the lines and the payments and ask: "Post the payroll journal for <month> to <app>?"
4. **On yes:** approve, check. Follow `progress`: an id means it is in the app; `started` with no id means look in the app for reference `PAYROLL-<month>` before creating. Else `step started`, create from `payload.journal`, `step created --ref <id>`. Read it back: lines must equal the payload. Then `executed`, and `check --save ENTITY/<month>/payroll/posted.json`. No journal tool: `journals.py csv` writes an import file for the user.
5. **History:** `python3 "SCRIPTS/payroll.py" record --in ENTITY/<month>/payroll/posted.json --history ENTITY/payroll/history.json`. Running it again changes nothing; other figures for the month are refused, and `--replace` is only for the user's word that this run replaces the earlier one.
6. **Payout list:** `payroll.py record --in …/posted.json --csv ENTITY/<month>/payroll/payout.csv`. Show it. The user pays from the bank.
7. **Older postings** made before the posting carried the pay sheet: `record` asks for `--result …/result.json` and takes it only when its journal equals the approved one; add `--confirmed` only on the user's word that the printed payments are the approved ones.

Tell the user what follows: salary bank lines are matched by reference in `/bank-and-recon code`; tax withheld and statutory dues are paid on their dates (`/close-month taxes`, `/close-month calendar`).

Task `payroll.post`: `done` when the journal is in the books, the month is in the history and the payout list exists.
