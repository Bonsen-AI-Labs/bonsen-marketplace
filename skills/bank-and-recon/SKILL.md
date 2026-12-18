---
name: bank-and-recon
description: Bank and card work for a month. Converts a bank statement export into the CSV an accounting app imports, with a script that checks every row against the bank's balances. Codes bank and card lines by the client's own rules in a Rulebook Sheet and builds one journal import file. Reconciles each bank or card account so the statement balance equals the books. Use when the user asks to convert or import a bank statement, code or categorise bank lines, pull up a rulebook, or reconcile an account.
---

One workflow, three modes. Pick the mode from what the user asked, read its file, and follow it. Read only the file of the mode you run. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `convert` | convert, map or import a bank statement | `REFS/convert.md` |
| `code` | code or categorise bank and card lines, or pull up a month's rulebook | `REFS/code-lines.md` |
| `reconcile` | reconcile a bank, card or control account | `REFS/reconcile.md` |

The usual order in a month is convert, code, reconcile. When the user names no mode, ask which one.

## Every run

1. Follow the `composio` skill for every app call. A model never retypes or sums bank numbers: scripts do.
2. **Entity.** `ENTITY` is the folder of the company or client this run is for, `.finance/<entity>/` in the user's working folder. Find it as `setup`'s `references/state.md` says. `convert` works without one. For the other modes, no entity yet: tell the user to run `/setup` and stop.
3. **Company rules.** If `ENTITY/profile/bank-and-recon.md` exists, read it before the mode's steps. It holds this company's own rules for this workflow. A company rule wins over a default in the mode file. It never overrides a "Never" rule, the user's yes before a write, or a check a script makes. When the user states a lasting rule in this conversation, offer once to save it there.
4. **Status.** With `stories.source` `notion` in the settings, work only on a story a person has started and report in it (`setup`'s `references/state.md`, "Stories in Notion"). At the end of `code` and `reconcile`, record the status for the month so the close can see it: `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`. The mode file names the task and status.
5. Nothing is written to an accounting app without the user's yes in this conversation.
