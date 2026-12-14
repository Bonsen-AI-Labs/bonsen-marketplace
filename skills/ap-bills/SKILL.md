---
name: ap-bills
description: Vendor bills from inbox to books. Gathers or scans vendor invoices from the user's email, chats and notes into their storage folder, extracts and verifies a month's invoices into a review sheet, posts the reviewed ones to the accounting app as draft bills after the user's yes, and emails a month summary. Use when the user asks to gather, collect, scan, extract, review, post or push vendor invoices or bills, or for a month's invoice summary.
---

One workflow, five modes. Pick the mode from what the user asked, read its file, and follow it. Read only the file of the mode you run. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `gather` | gather, collect or fetch invoices (also what a schedule runs) | `REFS/gather.md` |
| `scan` | scan the sources over a period they choose | `REFS/scan.md`, then `REFS/gather.md` |
| `extract` | extract or review a month's invoices (`YYYY-MM`) | `REFS/extract.md` |
| `post` | post or push reviewed invoices to the books (`YYYY-MM`) | `REFS/post-bills.md` |
| `summary` | send or show a month's invoice summary | `REFS/summary.md` |

The usual order in a month is gather (or scan), extract, review, post, summary. When the user names no mode, ask which one.

## Every run

1. Follow the `composio` skill for every app call.
2. **Entity.** `ENTITY` is the company folder: the folder of the company or client this run is for. A path written without `ENTITY/` is relative to it, for example `settings.json` and `<YYYY-MM>/payables/results.json`. Local run: these are under `.finance/<entity>/` in the user's working folder. Find it as `setup`'s `references/state.md` says, with the entity id when the request names one. No entity yet: tell the user to run `/setup` and stop. A scheduled run names its entity id; if it does not, or the id is unknown, it stops and writes nothing.
3. **Records and lessons.** Skip this step in a hosted run. When `settings.lessons.record` is `true`, read `setup`'s `references/lessons.md` and follow it: read this task's lessons before the mode's steps, and record a lesson when the run goes wrong. When `settings.records.store` is `notion` or `settings.context.where` is not `local`, also read `setup`'s `references/records.md` first: the settings copy is rebuilt from the context, and rows replace the local state files in steps 5 and 6.
4. **Company rules.** If `profile/ap-bills.md` exists, read it before the mode's steps. It holds this company's own rules for this workflow (for example which vendors are personal, a vendor's account or tax rate). A company rule wins over a default in the mode file. It never overrides a "Never" rule, the user's yes before a write, or a check a script makes. When the user states a lasting rule in this conversation, offer once to save it there.
5. **Status.** At the end of the mode, record its status for the month so the close can see it (with a Notion store, as a `run` row, as `records.md` says): `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`. The mode file names the task and status, and says when a run skips this step.
6. **Writes to the accounting app** happen only in `post` mode, and only for items in a saved proposal that the user approved, as that mode says.
