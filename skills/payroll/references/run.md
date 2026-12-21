# Run mode

**Goal:** one month's pay sheet that the user approves, worked out by the company's own method. Nothing is written to the accounting app.

## The method (once)

Payroll runs only on `ENTITY/profile/payroll.json` (the values the script uses: country, tax regime and method, leave day rate, professional tax, statutory rows, payment reference, accounts, employees with gross and components) and `payroll.md` (who approves, pay date, where leave days come from, joiners and leavers, what counts as a reimbursement). Build them from what the user has: a method document, a past salary sheet, another tool's export, or answers. Read the options at the top of `SCRIPTS/payroll.py` first.

- Tax slabs come from the country pack `SCRIPTS/<country>_income_tax.json`; statutory rows from `SCRIPTS/<country>_payroll.json`, saving only those the user confirms apply. No pack: ask for the table and save it as `tax_table`. Tell the user the pack's `as_of` date and that they confirm it once against the official source.
- Account names are read from the chart and the last payroll journal in the books (`{name}` or `{emp_id}` when the books keep one account per employee).
- Ask which tax method the company uses; never choose it.
- A rule the script cannot follow is written `Not automated: calculate by hand`, and each run says so.
- **Prove it once:** before the first real month, run a past month the user already paid and compare each employee's tax and net pay. Each difference is a question; fix the method, not the result.

## A month

1. **Inputs** per employee: unpaid leave days, claims to pay back, advances, arrears, joiners and leavers, from where `payroll.md` says or what the user gives. A claim already posted (`/ap-bills claims`) goes in `claims` with its id, amount and payable account; only money not in the books goes in `reimbursement`; never both. Show a short table and have the user confirm. An employee with no leave figure is asked about, never assumed zero.
2. **History.** Pass `ENTITY/payroll/history.json` whole. First run mid-year: ask for each employee's earnings, tax and leave cuts so far and save them there.
3. **Run** with `month`, `tax_table`, `policy` (the profile without employees and sheet), `employees`, `inputs`, `history` saved as `input.json`: `python3 "SCRIPTS/payroll.py" run --in ENTITY/<month>/payroll/input.json --out ENTITY/<month>/payroll/result.json`. An error names the input to fix.
4. **Check** from the result: show every warning; list each employee whose net pay changed from last month with the reason from the inputs (no reason is a question).
5. **Pay sheet**, private to the user, in the review format: one row per employee (gross, leave days and cut, earned, arrears, reimbursement, claims, advance, tax, professional tax, each statutory row, net, reference), each employee's tax working on a second tab, totals from `totals`. Ask: "Approve the pay sheet for <month>?" On yes the result is fixed; a change after that is a new run. Next: `/payroll post <month>`.

Task `payroll.run`: `done` when approved, `pending_approval` while it waits, `blocked` with the missing input.
