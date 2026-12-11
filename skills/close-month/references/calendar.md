# Calendar mode

Show what must be filed or paid, and when.

1. **Rules.** The country pack `SCRIPTS/<country, lower case>_calendar.json` for `compliance.country` in the settings, unless `ENTITY/profile/close-month.json` has its own `calendar`. No pack and no own calendar: ask the user for their filings and dates and save them as `extra` rows.
2. **Input** for `python3 "SCRIPTS/close.py" calendar`: `pack`, `registrations` (`compliance.registrations`), `from` (default today less 30 days), `to` (default today plus 60 days), `as_of` today, `done` from `ENTITY/compliance/done.json`, and `overrides` and `extra` from the profile.
   The script refuses a registration with no filing frequency (an older `gst` with no `gst_monthly` or `gst_quarterly`). Never pick one: ask the user how often they file, save that key in `compliance.registrations` in place of the bare one, and run again.
3. **Show** three groups from the result: **Overdue**, **Due in the next 7 days**, **Coming up**. Each row: due date with its weekday, what, the period it is for, days left. Then the pack's `as_of` date and its `note`, once. Then each entry of `ambiguous_done`: a filing saved for a whole year, from before each instalment had its own key. It marks no row. Ask the user which of its `candidates` were paid, with the date and reference, and replace the entry in `ENTITY/compliance/done.json` with those `done_key`s. Never pick them yourself.
4. **Say what the dates do not know:** they are not moved for weekends, public holidays or an extension the government gives. The user confirms a date that falls on a holiday.
5. **Link each row to its work:** tax withheld to `/tax-compliance tds`, the indirect tax return to `/tax-compliance gst-returns`, advance tax to `/tax-compliance income-tax`, payroll dues to the payroll result of the month.
6. **Mark as done** only when the user says a filing or payment was made: add the row's `done_key`, as the script printed it, to `ENTITY/compliance/done.json` with the date and the reference they give. Each instalment of a tax has its own `done_key`: one paid instalment never marks the others.
7. **Reminders.** Offer once to run this mode on a schedule (weekly is usual) and send the overdue and due-soon rows to the address in `review.notify`, when the host has a scheduler.
