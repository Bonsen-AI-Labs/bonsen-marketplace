# Run mode

**Goal:** take the month as far as it can go without the user, then ask for everything at once. Month: the one given, else the one that just ended.

1. **Task list.** Run `python3 "SCRIPTS/close.py" checklist` with: `template` (`ENTITY/profile/close-checklist.json`, else `SCRIPTS/close_checklist.json`); `close` (`ENTITY/<month>/close.json`); `registrations` (`company.registrations`); `skip` and `extra` from the profile; `parts.bank_accounts`, every active bank and card account as `{"id", "ending"}`, read from the app as well as the profile. Never leave an account out because it has no statement yet. `missing_parts` and `ambiguous_records` are shown as written.
2. **Tracker.** One row per task: phase, task, status, note, waits for. Then `<done> of <total>`, what waits for approval, what is blocked and why. For a status question, add the dates due in the next 14 days and stop.
3. **Work the open tasks.** For each key in `next`, load the skill before the dot and run the mode after it, up to the point it asks for a yes. Do not stop between tasks to ask. A task that needs something only the user has (a statement, leave days, a portal file) is left with that one need written down. Run the checklist again after each task, until `next` holds only tasks that wait for the user.
4. **One review,** most important first: **Approve** (each proposal, what it writes, its total, its sheet link), **Give** (each missing input and what it holds up), **Decide** (each question). A yes is recorded for its own proposal only.
5. After the answers, do the approved writes through each task's own mode, and go back to step 3 until nothing moves. Report the tracker, what was written (linked), what waits and for whom, and the dates due soon. When `ready_to_lock` is true, offer `/close-month lock`.

Never run a task whose `waits_for` is not empty. A task the company does not do is removed in the profile, not skipped in a run.

## Calendar

Run `close.py calendar` with `pack` (`SCRIPTS/<country>_calendar.json`, or the profile's own `calendar`), `registrations`, `from` (today less 30 days), `to` (today plus 60), `as_of`, `done` from `ENTITY/compliance/done.json`, and the profile's `overrides` and `extra`. A registration with no filing frequency is refused: ask how often they file and save it (for example `gst_monthly`). Show Overdue, Due in 7 days, Coming up, each with weekday, period and days left, then the pack's `as_of` and note. Dates are not moved for holidays or extensions: say so. Mark a row done only when the user says it was filed or paid, with its `done_key`, date and reference; each instalment has its own key. `ambiguous_done` entries are asked, never picked.

## Year-end

List the work with a status per line, then work it like a run, each line through its own mode and approvals:
- Every month of the year locked.
- Balances agree with outside records: bank and card accounts on the last day; balance confirmations drafted for large customers and vendors (sent on yes); tax withheld by customers against the portal's credit statement; the year's GST returns and TDS deposits against the books.
- Year-end entries: a full year of depreciation agreeing with the asset schedule, disposals removed; prepaid, accrued, unbilled and deferred balances each backed by a list; foreign balances at the closing rate; the income tax provision from `taxes`; owners' accounts by the agreement in the profile (else `Not automated`).
- Statements for the year beside last year, large changes explained (`/reporting`).
- The new year opened: numbering, calendar, schedules, and the tax tables' `as_of` checked against the new year's rules.

Say once: a person approves and signs the statements, files the annual returns, arranges the audit when required, and signs with their own signature.
