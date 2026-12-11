---
name: close-month
description: Runs and tracks the month-end close. Shows every task of the month with its status and what blocks what, runs the open tasks in order through the other skills and collects their approvals in one review, posts the adjusting entries (prepaid costs, depreciation, accruals, unbilled and deferred revenue, currency revaluation), keeps the calendar of filing and payment dates, builds the close binder, locks the month, and lists the year-end work. Use when the user asks to close the month or the books, for the close status or checklist, month-end entries or accruals, what is due or a compliance calendar, to lock a period, or for year-end.
---

The control skill of the plugin: it knows the order of the month and the state of every task. Pick the mode from what the user asked, read its file, and follow it. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `run` | close the month, do the month end, or "do everything that is open" | `REFS/run.md` |
| `status` | see where the close stands | `REFS/run.md`, steps 1 and 2 only |
| `adjust` | post month-end entries: prepaid costs, depreciation, accruals, unbilled revenue, currency | `REFS/adjust.md` |
| `calendar` | see what is due to be filed or paid, and when | `REFS/calendar.md` |
| `binder` | put the month's working papers in one place | `REFS/binder.md` |
| `lock` | lock the month | `REFS/lock.md` |
| `year-end` | prepare the year-end | `REFS/year-end.md` |

## Every run

1. Follow the `composio` skill for every app call, and its `references/accounting.md` for the accounting app.
2. **Entity.** `ENTITY` is the folder of the company this run is for, `.finance/<entity>/`. Find it as `setup`'s `references/state.md` says. No entity yet: tell the user to run `/setup` and stop.
3. **Company rules.** Read `ENTITY/profile/close-month.md` and `close-month.json` when they exist: the schedules, the materiality, tasks the company skips or adds. A company rule never overrides a "Never" rule, the user's yes before a write, or a check a script makes.
4. **No arithmetic by the model.** `SCRIPTS/schedules.py` works out every adjusting entry, `SCRIPTS/journals.py` checks every journal, `SCRIPTS/close.py` works out the task list and the dates.
5. **A task's status is set only by the mode that does the task.** This skill reads the status of other skills' tasks and never marks one of them done.
6. **Status of this skill's own tasks:** `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`.
7. **Writes** go through a saved proposal the user approved. A run with nobody present never approves anything: it stops at `pending_approval` and reports.
