---
name: payroll
description: Monthly payroll by the company's own method. Works out each employee's pay with a script (unpaid leave, tax withheld on salary, professional tax, provident fund and other statutory deductions, reimbursements, advances), shows the pay sheet for approval, posts the payroll journal to the accounting app, gives the bank payout list, and makes payslips. Use when the user asks to run payroll, calculate salaries, post the salary journal, or make payslips.
---

One workflow, three modes. Pick the mode from what the user asked, read its file, and follow it. Read only the file of the mode you run. `REFS` is the absolute path of this skill's `references/` directory and `SCRIPTS` of its `scripts/` directory.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `run` | run payroll or work out salaries for a month | `REFS/run.md` |
| `post` | post the payroll journal, or get the bank payout list | `REFS/post.md` |
| `payslips` | make or send payslips | `REFS/payslips.md` |

The order in a month is run, post, payslips. Payslips are made only from the payroll that was posted. When the user names no mode, start with `run`.

## Every run

1. Follow the `composio` skill for every app call, and its `references/accounting.md` for the accounting app.
2. **Entity.** `ENTITY` is the folder of the company this run is for, `.finance/<entity>/` in the user's working folder. Find it as `setup`'s `references/state.md` says. No entity yet: tell the user to run `/setup` and stop.
3. **Company method.** Payroll runs only on the company's own method: `ENTITY/profile/payroll.json` (the values the script uses) and `ENTITY/profile/payroll.md` (the rules in words). Neither exists: build them first, as `REFS/policy.md` says. A company rule never overrides a "Never" rule, the user's yes before a write, or a check a script makes.
4. **No arithmetic by the model.** `SCRIPTS/payroll.py` works out every figure. Never work out, round, add or change a pay figure yourself. When the user disagrees with a figure, change the input or the policy and run the script again.
5. **Privacy.** Pay is private. Show it only to the user. Never put it in an email, a shared sheet or a storage folder unless the user says which one. One employee never sees another's pay.
6. **Status.** At the end of the mode, record its status: `python3 "SCRIPTS/finance_state.py" status --month-dir ENTITY/<YYYY-MM> --task <task> --status <status> --note "<one line>"`.
7. **Writes** to the accounting app happen only in `post` mode, for items of a saved proposal the user approved. This plugin never moves money: a person pays from the bank.
