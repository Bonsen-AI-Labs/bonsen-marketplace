# Payslips mode

**Goal:** one payslip per employee showing exactly what was paid. Nothing is worked out here.

1. **Posted payroll.** Write `ENTITY/<month>/payroll/posted.json` fresh: `STATE check --month-dir ENTITY/<month> --proposal <id> --item journal:PAYROLL-<month> --save ENTITY/<month>/payroll/posted.json` on the month's payroll proposal. `already_executed` with `saved`: go on. Another `proposal` named: check that one. No `payload`: stop and tell the user. Anything else: not posted yet. Until then the user may review drafts from `result.json` marked "Draft: not posted", never saved or sent.
2. Run `python3 "SCRIPTS/payroll.py" payslips --in ENTITY/<month>/payroll/posted.json --month <month> --out ENTITY/<month>/payroll/payslips.json`. A posting older than the pay sheet: the script asks for `--result` and prints what it would take; add `--confirmed` only on the user's word. It refuses a result that is another pay sheet: make no payslip from new figures.
3. **One document per employee** with only their entry: company, month, name and id, leave days; earnings (components, arrears, reimbursement, `claims_settled`); deductions; net pay and payment reference; year to date. Every figure copied from the entry. Its net pay must equal the entry's `payment.amount`.
4. **Save** where `sheet.store_in` says, after the user's yes for that folder. **Send** only when asked, one email per employee to their own address, after the user approves the address list. Never send the pay sheet.

Task `payroll.payslips`: `done` when every employee has a payslip.
