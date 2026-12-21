---
name: ap-bills
description: Vendor bills from inbox to books. Gathers vendor invoices from the user's email, chats and notes into their storage folder, extracts and verifies a month's invoices into a review sheet, posts the approved ones to the accounting app, and emails a month summary. Use when the user asks to gather, collect, scan, extract, review, post or push vendor invoices or bills, or for a month's invoice summary.
---

Follow the `ground-rules` skill first. Then run the mode the request names, reading only its file. `REFS` is this skill's `references/` folder and `SCRIPTS` its `scripts/` folder.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `gather` | gather, collect or scan invoices from their sources, for a month or a period | `REFS/gather.md` |
| `extract` | extract or review a month's invoices | `REFS/extract.md` |
| `post` | post or push a month's approved invoices to the books | `REFS/post.md` |
| `summary` | send or show a month's invoice summary | `REFS/summary.md` |

A month is `YYYY-MM`, given by the user or the run. The usual order is gather, extract, post, summary. Records of a month live in `ENTITY/<YYYY-MM>/payables/results.json` (`REFS/results.md`). Company rules for this workflow are in `ENTITY/profile/ap-bills.md`.

At the end of a mode, record its status with the task `ap-bills.<mode>`: `done` when nothing waits for a person, else `pending_approval` or `in_progress` with a count in the note.
