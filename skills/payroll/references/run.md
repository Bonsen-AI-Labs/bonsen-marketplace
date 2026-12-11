# Run mode

Work out one month's pay and get the pay sheet approved. Nothing is written to the accounting app here. Month: the `YYYY-MM` the user gave, else the month that just ended.

1. **Read the method.** `ENTITY/profile/payroll.json` and `payroll.md`. Missing: follow `REFS/policy.md` first.
2. **This month's inputs.** For every employee get: unpaid leave days, expense claims to pay back, advances to recover, arrears, and anyone who joined or left. An expense claim already posted to the books (`/ap-bills claims`) goes in `claims`, with its claim id, its amount and the account it is owed on: the journal clears that amount and books no expense. Only an amount that is not in the books goes in `reimbursement`. Never put the same money in both. Take them from where `inputs_from` says, or from what the user gives in any form (a sheet, a message, a screenshot). Show what you read as a short table and have the user confirm it. An employee with no leave figure is asked about: never assume zero in silence.
3. **Earlier months.** `ENTITY/payroll/history.json` holds one entry per month already paid (`{"<YYYY-MM>": {"<emp id>": {"leave_cut", "tax", "earned"}}}`). Pass it whole as `history`: the script adds up only this tax year. First run in the middle of a tax year: ask the user for each employee's earnings, tax withheld and leave cuts so far, by month or as one total, and save them there.
4. **Build the input** as `ENTITY/<month>/payroll/input.json`: `month`, `tax_table`, `policy`, `employees`, `inputs`, `history`. Copy values from the profile and the confirmed inputs only.
5. **Run** `python3 "SCRIPTS/payroll.py" run --in ENTITY/<month>/payroll/input.json --out ENTITY/<month>/payroll/result.json`. An error names what is wrong: fix the input and run again.
6. **Check**, from the result only:
   - Every warning in `warnings` is shown to the user.
   - Against last month's result: list each employee whose net pay changed, with the reason from the inputs (leave, claim, joiner). A change with no reason is a question.
   - The journal balances (the script stops when it does not).
   - A rule in `payroll.md` marked `Not automated`: tell the user it was not applied.
7. **Pay sheet.** Show it in the format `review.format` in the settings says, private to the user. One row per employee: gross, unpaid leave days, leave cut, earned, arrears, reimbursement, advance, tax, professional tax, each statutory deduction, net pay, payment reference. A second tab holds each employee's tax working (`tax_working`). Totals come from `totals`. Then one question: "Approve the pay sheet for <month>?"
8. **On yes**, save the approved result as it is. Changes after that are a new run. Tell the user the next step: `/payroll post <month>`.
9. **Status.** Task `payroll.run`: `done` when the pay sheet is approved, `pending_approval` while it waits, `blocked` with the missing input when an input is missing.

A run with nobody present stops after step 6 and sets `pending_approval`.
