# Lock mode

Lock the month in the accounting app so nothing in it changes. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

1. **Check.** Run `python3 "SCRIPTS/close.py" checklist` as `REFS/run.md` step 1 says. `ready_to_lock` false: show `blocks_lock` with each task's status and note, and stop. Lock anyway only when the user says so for each open task by name; record that in the note of the lock task.
2. **Last look:** the trial balance balances, every bank account's reconciliation shows no difference, no proposal of the month is approved but not written, and the earlier month is locked. Show each as yes or no.
3. **Proposal.** Save `ENTITY/<month>/proposals/lock-<n>.json`, one item, `key` `lock:<month>`, with the new lock date (the last day of the month). Ask: "Lock the books up to <date>?"
4. **On yes:** `STATE approve`, `STATE check`, set the lock date in the app (operation: lock a period), read it back, `STATE executed`. The app has no lock, or no tool for it: tell the user where to set it in the app, and mark the item written only after they say it is done.
5. **Status.** Task `close-month.lock`, `done`.

## Reopening

A locked month is changed only when the user asks for it in plain words and says why. Save the reason and the date in `ENTITY/<month>/close.json` as the note of the lock task, set it back to `in_progress`, and after the change run the statements again: a reopened month has new figures.
