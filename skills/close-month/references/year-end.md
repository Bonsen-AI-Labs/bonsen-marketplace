# Year-end mode

List and drive the work that closes a financial year. Each line is done through the mode named, with that mode's own approvals. Show the list with a status for each line, then work it like `REFS/run.md`.

1. **Every month of the year is locked.** List the months that are not.
2. **Balances agree with the outside world:**
   - Each bank and card account to its statement on the last day (`/bank-and-recon reconcile`).
   - Receivables and payables: draft a balance confirmation for each large customer and vendor, send on the user's yes, and track the answers.
   - Tax withheld by customers: the receivable in the books against the tax credit statement the user downloads from the tax portal.
   - Indirect tax: the year's returns against the books, month by month (`/tax-compliance gst-returns` keeps each month's figures).
   - Tax withheld on payments: the year's deposits against the payable accounts (`/tax-compliance tds`).
3. **Year-end entries** (`/close-month adjust` for the last month):
   - Depreciation for the full year agrees with the fixed asset schedule. Assets sold or scrapped are removed.
   - Prepaid, accrued, unbilled and deferred balances each have a list that adds up to the balance.
   - Foreign currency balances are at the closing rate.
   - Income tax for the year: the estimate from `/tax-compliance income-tax` as the provision, less advance tax and tax withheld.
   - Owners' accounts: salary, interest and profit share as the agreement says. The rule is in `close-month.md`; not there: ask, and mark `Not automated` what the scripts cannot do.
4. **Statements for the year** (`/reporting-fpa statements` for the full year), with last year beside them, and every large change explained (`/reporting-fpa flux`).
5. **Binder for the year** (`REFS/binder.md`, for the year): the papers an auditor asks for first.
6. **Open the new year:** numbering restarts where the profile says so, the calendar is rebuilt, schedules carry forward, and tax tables are checked against the new year's rules (their `as_of` date is shown to the user).

## What a person must do

Say this once, at the end. A person who is allowed to must: approve and sign the financial statements, file the annual returns and the income tax return on the government portals, have the accounts audited when the law requires it, and sign with their own digital signature. This plugin prepares the figures and the papers for each of these and never does them.
