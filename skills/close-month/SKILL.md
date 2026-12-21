---
name: close-month
description: Runs and tracks the month-end close. Shows every task of the month with its status and what blocks what, runs the open tasks through the other skills and collects their approvals in one review, posts recurring and adjusting journals (salaries booked by journal, depreciation, prepaid costs, accruals, unbilled and deferred revenue, currency), works out tax withheld, GST and advance tax, keeps the calendar of filing and payment dates, locks the month, and lists the year-end work. Use when the user asks to close the month or the books, for the close status, month-end entries or accruals, TDS, GST or advance tax, what is due, to lock or reopen a period, or for year-end.
---

Follow the `ground-rules` skill first. Then run the mode the request names, reading only its file. `REFS` is this skill's `references/` folder and `SCRIPTS` its `scripts/` folder. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `run` | close the month, "do everything that is open", or see the close status | `REFS/run.md` |
| `calendar` | see what is due to be filed or paid | `REFS/run.md`, "Calendar" |
| `adjust` | post recurring or month-end journals | `REFS/adjust.md` |
| `taxes` | tax withheld (TDS) and its deposit, GST match and return, advance tax | `REFS/taxes.md` |
| `lock` | lock or reopen the month, or put its papers together | `REFS/lock.md` |
| `year-end` | prepare the year-end | `REFS/run.md`, "Year-end" |

Company rules are in `ENTITY/profile/close-month.md` and `close-month.json` (schedules, recurring journals, tasks it skips or adds, materiality). Tax rates, codes, thresholds and dates come from a table, never from memory: the company's own in its profile, else the country pack `SCRIPTS/<country, lower case>_<topic>.json` for `company.country`. Every tax result names the table's `as_of` date; the first time a pack is used, tell the user it comes from secondary sources and must be confirmed once.

**Limits.**
- Scripts work out every figure: `close.py` the task list and dates, `schedules.py` the adjusting entries, `journals.py` checks every journal, `tds.py`, `gst.py` and `advance_tax.py` the taxes.
- A task's status is set only by the mode that does the task. This skill reads other skills' tasks and never marks them done.
- This plugin never logs in to a tax portal, files a return or pays a tax. It gives the figures and the data to file with, and says once, at the end, what a person must do and by when.
- A row a script marks for review (a payment abroad, a missing tax id, a threshold just passed) is decided by a person.

At the end of a mode, record its status with the task `close-month.<mode>`.
