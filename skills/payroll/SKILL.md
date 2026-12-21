---
name: payroll
description: Monthly payroll by the company's own method. Works out each employee's pay with a script (unpaid leave, tax withheld on salary, professional tax and other statutory deductions, reimbursements, claims, advances), shows the pay sheet for approval, posts the payroll journal, gives the bank payout list, and makes payslips from what was posted. Use when the user asks to run payroll, calculate salaries, post the salary journal, or make payslips.
---

Follow the `ground-rules` skill first. Then run the mode the request names, reading only its file. `REFS` is this skill's `references/` folder and `SCRIPTS` its `scripts/` folder. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

| Mode | The user asks to | Read |
| --- | --- | --- |
| `run` | run payroll or work out a month's salaries, or set up the payroll method | `REFS/run.md` |
| `post` | post the payroll journal, or get the payout list | `REFS/post.md` |
| `payslips` | make or send payslips | `REFS/payslips.md` |

The order is run, post, payslips. Files of a month are in `ENTITY/<month>/payroll/`; the paid months are in `ENTITY/payroll/history.json`.

**Limits.**
- `SCRIPTS/payroll.py` works out every pay figure (its header lists every option). Never work out, round or change one yourself. When the user disagrees with a figure, change the input or the method and run again.
- Pay is private. Show it only to the user. It goes into no email, shared sheet or storage folder the user did not name, and one employee never sees another's pay.
- This plugin never moves money and never saves a bank account number, tax identity number or home address. The payout list has the employee's id, name, amount and reference only.
- Payslips and the tax deposit use only the payroll that was posted (`posted.json`, written from the approval log), never `result.json`, which a later run can replace.

At the end of a mode, record its status with the task `payroll.<mode>`.
