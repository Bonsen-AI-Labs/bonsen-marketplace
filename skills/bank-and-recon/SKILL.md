---
name: bank-and-recon
description: Bank and card work for a month. Converts a bank statement export into the CSV an accounting app imports, with a script that checks every row against the bank's balances. Codes bank and card lines by the company's own rules and past entries, matching bill payments first, and posts the approved ones. Reconciles each bank or card account so the statement balance equals the books. Use when the user asks to convert or import a bank statement, code or categorise bank lines, see the rules, or reconcile an account.
---

Follow the `ground-rules` skill first. Then run the mode the request names, reading only its file. `REFS` is this skill's `references/` folder and `SCRIPTS` its `scripts/` folder. Scripts read, match and sum every bank number; the model never retypes one.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `convert` | convert, map or import a bank statement | `REFS/convert.md` |
| `code` | code or categorise bank and card lines, or see the rules | `REFS/code.md` |
| `reconcile` | reconcile a bank, card or control account | `REFS/reconcile.md` |

The usual order is convert, code, reconcile. Working files go in `ENTITY/<YYYY-MM>/bank/`. Company rules for this workflow are in `ENTITY/profile/bank-and-recon.md` and its coding rules in `ENTITY/profile/bank-and-recon.json`. `convert` needs no entity.

At the end of `code` and `reconcile`, record the status with the task `bank-and-recon.<mode>` (reconcile adds `.<account>`).
