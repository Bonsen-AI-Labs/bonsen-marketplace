# The company's payroll method

Payroll needs two private files in `ENTITY/profile/`. Build them once, from whatever the user has: a document that describes the method, a past salary sheet, another tool's export, or answers to questions. Follow `setup`'s `references/profile.md` for how to sort and save what the user gives.

## `payroll.json`

```json
{
  "country": "<ISO code>", "state": "<code, when a tax depends on it>",
  "tax": { "regime": "<a regime name in the country pack>", "method": "level_with_leave_saving | remaining_months" },
  "leave": { "day_rate": { "basis": "fixed | calendar | working", "days": 30 } },
  "professional_tax": { "min_earned": 0, "amount": 0, "month_amounts": {} },
  "statutory": [],
  "payment_reference": "SALARY {YYYY}-{MM} {emp_id}",
  "accounts": { "salary_expense": "<account name in the books>", "salary_payable": "<account name>", "tax_payable": "<account name>" },
  "employees": [ { "id": "E01", "name": "<name>", "monthly_gross": 0, "joined": "<date, when in this tax year>", "left": null, "extra_annual_income": 0,
                   "components": [ { "name": "Basic", "percent_of_gross": 50 }, { "name": "Allowance", "remainder": true } ] } ],
  "inputs_from": "<where each month's leave days and claims come from>",
  "sheet": { "store_in": "<storage folder, optional>" }
}
```

- `policy` for the script is this file without `employees`, `country`, `state`, `inputs_from` and `sheet`. The full list of options is at the top of `SCRIPTS/payroll.py`: read it before you write the file.
- **Tax table.** Use the regime `tax.regime` from the country pack `SCRIPTS/<country, lower case>_income_tax.json`. No pack for the country: ask the user for the slabs, deduction, rebate, surcharge and cess, and save them as `tax_table` in this file. Tell the user the pack's `as_of` date and that they must confirm the table against the official notification once.
- **Statutory deductions and professional tax.** Offer the rows in `SCRIPTS/<country>_payroll.json`. Ask which apply to this company: many apply only above a head count. Save only the ones the user confirms.
- **Accounts.** Read the chart of accounts and the last payroll journal in the books, and use the same account names. A name may carry `{name}` or `{emp_id}` when the books keep one account per employee.
- **Tax method.** Ask which one the company uses and show both in one line each. Never choose for the user.
- Never save a bank account number, a tax identity number or a home address. The payout list uses the employee's name and id only.

## `payroll.md`

Rules in words: who approves payroll, the pay date, where leave days come from, how a joiner's or leaver's first or last month is paid, what counts as a reimbursement, where the pay sheet is stored. A method the script cannot follow is written with the line `Not automated: calculate by hand`, and the run tells the user so.

## Prove it once

Before the first real run, run the script on a past month the user has already paid and compare each employee's tax and net pay with what was paid. Every difference is a question for the user: fix the policy, not the result. Save the files only when the past month agrees or the user accepts each difference.
