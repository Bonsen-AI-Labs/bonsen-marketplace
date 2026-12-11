# Payslips mode

Make one payslip per employee from the payroll that was posted. Nothing is worked out here, and nothing is read from `ENTITY/<month>/payroll/result.json`: a later run can replace that file, and a payslip must show what the employee was paid.

0. **The posted payroll.** `ENTITY/<month>/payroll/posted.json` is the pay sheet the user approved in post mode. Not there: get it as `REFS/post.md` step 1 says (`STATE check` on the month's payroll proposal prints it for a journal already written). The month's payroll is not posted: stop, payslips come after `post`. Then run `python3 "SCRIPTS/payroll.py" payslips --in ENTITY/<month>/payroll/posted.json --out ENTITY/<month>/payroll/payslips.json`. Every figure on a payslip is copied from its entry there.
   - A posting saved before it held the employees' rows: the script asks for `--result ENTITY/<month>/payroll/result.json` and uses it only when its payments and history line equal the approved ones (`source` says so). For a journal approved alone it also needs `--confirmed`, as post mode step 5 says.
   - It refuses when the result on file is another pay sheet: the rows of the posted payroll are not on file. Make no payslip from the new figures. Ask the user for the pay sheet they approved, or tell them payslips for this month cannot be made from the files.
1. **One document per employee**, in the host's document or PDF tool. Each holds only that employee's entry:
   - Company name, month, employee name and id, unpaid leave days.
   - Earnings: each pay component, arrears, reimbursement, expense claims paid back (`claims_settled`). Deductions: leave cut, tax withheld, professional tax, each statutory deduction, advance recovered.
   - Net pay, and the payment reference.
   - Year to date: earned and tax withheld, from the entry's `ytd`.
2. **Check** each payslip's net pay equals the entry's `payment.amount`, the amount approved for that employee, as text, before it is shown.
3. **Show** the list of payslips to the user. Save them where `sheet.store_in` in the payroll profile says, only after the user's yes for that folder.
4. **Send** only when the user asks, each to that employee's own address, one email per employee, through the email app in the settings. Show the list of addresses first and wait for the yes. Never send one employee's payslip to another person, and never send the pay sheet.
