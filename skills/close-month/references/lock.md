# Lock mode

Lock the month in the accounting app so nothing in it changes. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

1. **Check.** Run `python3 "SCRIPTS/close.py" checklist` as `REFS/run.md` step 1 says. `ready_to_lock` false: show `blocks_lock` with each task's status and note, and stop. Lock anyway only when the user says so for each open task by name; record that in the note of the lock task.
2. **Last look:** the trial balance balances, every bank account's reconciliation shows no difference, no proposal of the month is approved but not written, and the earlier month is locked. Show each as yes or no.
3. **Proposal.** Save `ENTITY/<month>/proposals/lock-<n>.json`, one item, `key` `lock:<month>:<lock_cycle>`, with the new lock date (the last day of the month). `lock_cycle` comes from `STATE status --month-dir ENTITY/<month>`: 1 for the first lock, one more after each reopening. Never count it yourself. Ask: "Lock the books up to <date>?"
4. **On yes:** `STATE approve`, `STATE check`, set the lock date in the app (operation: lock a period), read it back, `STATE executed`. The app has no lock, or no tool for it: tell the user where to set it in the app, and mark the item written only after they say it is done.
5. **Status.** Task `close-month.lock`, `done`. The script takes `done` only after the lock of this cycle has its `STATE executed` line (`lock_not_executed` otherwise). From then on it refuses a change to any task of the month (`month_locked`) until `STATE reopen`: reading the status, and setting a task to the status it already has, still work.

## Reopening

A locked month is changed only when the user asks for it in plain words and says why. Run `STATE reopen --month-dir ENTITY/<month> --approver "<name>" --reason "<why>"`: it records who reopened the month and why, sets the lock task back to `in_progress`, and starts a new lock cycle. Then open the period in the app. After the change, run the statements again (a reopened month has new figures) and lock again from step 1: the new lock has its own key, its own proposal and its own yes. A second try of a lock that is already written returns `already_executed` and changes nothing, also when the first lock was saved with the older key `lock:<month>` (it counts as cycle 1). A lock key with another cycle than `lock_cycle` is refused (`wrong_lock_cycle`). An unfinished write under the older key is finished under its own proposal, as `unfinished_write` says.
