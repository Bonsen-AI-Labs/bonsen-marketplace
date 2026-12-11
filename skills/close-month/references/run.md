# Run mode

Take the month as far as it can go without the user, then ask for everything at once. Month: the `YYYY-MM` the user gave, else the month that just ended.

1. **Task list.** Build the input for `python3 "SCRIPTS/close.py" checklist`:
   - `template`: `ENTITY/profile/close-checklist.json` when the company has its own, else `SCRIPTS/close_checklist.json`.
   - `close`: `ENTITY/<month>/close.json` (empty when the month is new).
   - `registrations`: `compliance.registrations` in the settings. `skip` and `extra`: from `ENTITY/profile/close-month.json`.
   - `parts.bank_accounts`: every active bank and card account of the company, as `{"id", "ending"}` from `ENTITY/profile/bank-and-recon.json` → `accounts` (the `bank-and-recon` skill's "Account ids"). Read the active accounts from the accounting app first and add any that are not in the list. The convert and reconcile tasks are done only when each id has its own `done` entry (`bank-and-recon.convert.<account id>`, `bank-and-recon.reconcile.<account id>`); `missing_parts` names the accounts that have none. Never leave an account out because it has no statement yet. The script refuses an id listed twice. `ambiguous_records` lists an older entry saved by the last four digits that more than one account has: it counts for no account, so show it and run that mode again for each account.
2. **Show the tracker:** one row per task in the order given: phase, task, status, note, waits for. Then one line: `<done> of <of> done`, what waits for the user's approval, what is blocked and why. In `status` mode, add the dates due in the next 14 days (`REFS/calendar.md`) and stop here.
3. **Work the open tasks.** For each key in `next`, in order: the part before the first dot is the skill, the rest is its mode. Load that skill, read that mode's file, and run it for this month up to the point where it asks for the user's approval. Do not stop between tasks to ask whether to go on. A task that needs something only the user has (a bank statement, the leave days, a file from the tax portal) is left with the one thing it needs written down.
4. **Run the task list again** after each task. Go on until `next` holds only tasks that wait for the user.
5. **One review.** Show everything that waits, in one message, most important first:
   - **Approve:** each saved proposal with what it will write, its total, and the link to its review sheet.
   - **Give:** each missing input, with which task it holds up.
   - **Decide:** each question a task raised.
   The user can answer all, some, or one. Record each yes for its own proposal only, as `setup`'s `references/state.md` says. A yes to one proposal is never a yes to another.
6. **After the answers,** do the approved writes through each task's own mode, then go back to step 3. Stop when nothing can move.
7. **Report:** the tracker again, what was written in this run (with links), what still waits and for whom, and the dates due in the next 14 days. When `ready_to_lock` is true, offer `/close-month lock`.

Never skip a task another task waits for, and never run a task whose `waits_for` is not empty. A task the company does not do is removed in the profile, not skipped in a run.

## With nobody present

A scheduled run does steps 1 to 4, saves the proposals, leaves every task that needs a yes at `pending_approval`, and sends the step 5 list to the address in `review.notify`. It approves nothing and writes nothing to the accounting app.
