# Payslips mode

Make one payslip per employee from the approved result. Nothing is worked out here: every figure is copied from `ENTITY/<month>/payroll/result.json`.

1. **One document per employee**, in the host's document or PDF tool. Each holds only that employee's row:
   - Company name, month, employee name and id, unpaid leave days.
   - Earnings: each pay component, arrears, reimbursement, expense claims paid back (`claims_settled`). Deductions: leave cut, tax withheld, professional tax, each statutory deduction, advance recovered.
   - Net pay, and the payment reference.
   - Year to date: earned and tax withheld, from the result's `ytd`.
2. **Check** each payslip's net pay equals `net_pay` in the result, as text, before it is shown.
3. **Show** the list of payslips to the user. Save them where `sheet.store_in` in the payroll profile says, only after the user's yes for that folder.
4. **Send** only when the user asks, each to that employee's own address, one email per employee, through the email app in the settings. Show the list of addresses first and wait for the yes. Never send one employee's payslip to another person, and never send the pay sheet.
