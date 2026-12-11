---
name: ap-bills
description: Vendor bills from inbox to books. Gathers or scans vendor invoices from the user's email, chats and notes into their storage folder, extracts and verifies a month's invoices into a review sheet, posts the reviewed ones to the accounting app as draft bills with the tax to withhold after the user's yes, and emails a month summary. Also employee expense claims and card spends. Use when the user asks to gather, collect, scan, extract, review, post or push vendor invoices or bills, for a month's invoice summary, or about expense claims and reimbursements.
---

One workflow, six modes. Pick the mode from what the user asked, read its file, and follow it. Read only the file of the mode you run. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `gather` | gather, collect or fetch invoices (also what a schedule runs) | `REFS/gather.md` |
| `scan` | scan the sources over a period they choose | `REFS/scan.md`, then `REFS/gather.md` |
| `extract` | extract or review a month's invoices (`YYYY-MM`) | `REFS/extract.md` |
| `post` | post or push reviewed invoices to the books (`YYYY-MM`) | `REFS/post-bills.md` |
| `summary` | send or show a month's invoice summary | `REFS/summary.md` |
| `claims` | handle employee expense claims or company card spends | `REFS/claims.md` |

The usual order in a month is gather (or scan), extract, review, post, summary. When the user names no mode, ask which one.

## Every run

1. Follow the `composio` skill for every app call.
2. **Entity.** `ENTITY` is the folder of the company or client this run is for, `.finance/<entity>/` in the user's working folder. Find it as `setup`'s `references/state.md` says, with the entity id when the request names one. No entity yet: tell the user to run `/setup` and stop. A scheduled run names its entity id; if it does not, or the id is unknown, it stops and writes nothing.
3. **Company rules.** If `ENTITY/profile/ap-bills.md` exists, read it before the mode's steps. It holds this company's own rules for this workflow (for example which vendors are personal, a vendor's account or tax rate). A company rule wins over a default in the mode file. It never overrides a "Never" rule, the user's yes before a write, or a check a script makes. When the user states a lasting rule in this conversation, offer once to save it there.
4. **Status.** At the end of the mode, record its status for the month so the close can see it: `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`. The mode file names the task and status.
5. **Writes to the accounting app** happen only in `post` mode, and only for items in a saved proposal that the user approved, as that mode says.
