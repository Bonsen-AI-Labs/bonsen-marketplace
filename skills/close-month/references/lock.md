# Lock mode

**Goal:** the month locked in the app once it is complete, with its papers in one place, and reopened only on a person's clear word.

## Lock

1. Run the checklist as `REFS/run.md` step 1. `ready_to_lock` false: show `blocks_lock` and stop. Lock anyway only when the user names each open task; that decision is the lock task's note.
2. **Last look,** yes or no each: the trial balance balances, each bank account reconciles with no difference, no approved proposal of the month is unwritten, the earlier month is locked.
3. **Papers.** One index page for the month: each working paper the modes saved (`close.json`, approvals and proposals, bank reconciliations, payables, receivables, payroll totals only, tax, schedules and journals, reports), the balance it supports, its file, and whether it is complete. A missing paper is listed as missing. Balance sheet accounts with no supporting paper are the open points. Upload it to storage only on a yes; a second index for the month gets a version number.
4. **Proposal.** One item, key `lock:<month>:<lock_cycle>` with `lock_cycle` from `STATE status` (never counted by you), lock date the month's last day. Ask: "Lock the books up to <date>?" On yes: approve, check, set the lock date in the app, read it back, executed. No lock in the app or no tool for it: tell the user where to set it, and mark it written only after they say it is done.
5. Task `close-month.lock` `done`. The script accepts it only after the lock's `executed` line, and then refuses any change to the month's tasks (`month_locked`) until it is reopened.

## Reopen

Only when the user asks in plain words and says why: `STATE reopen --month-dir ENTITY/<month> --approver "<name>" --reason "<why>"`. It records who and why and starts a new lock cycle. Open the period in the app, make the change, run the statements again, and lock again from step 1 with the new key and a new yes. `already_executed` on a lock means it is already written; `wrong_lock_cycle` means the key is stale.
