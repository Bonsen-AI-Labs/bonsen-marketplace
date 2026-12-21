# Taxes mode

**Goal:** the month's tax figures, checked against the books, ready for a person to pay and file. Run the parts the company's `registrations` call for. Results go in `ENTITY/<month>/tax/`.

## Tax withheld (task `close-month.tds`)

Tax on each bill is first set when the bill is posted (`/ap-bills post`). Here the whole month is checked and closed.

1. **Bills.** Every bill of the month with vendor, amount, tax shown on it and tax withheld in the books. Each vendor's `tds_kind`, `payee_type`, `has_tax_id`, `resident` and any `lower_certificate` come from `vendors` in `ENTITY/profile/ap-bills.json`. A vendor with no kind: propose one from what it sells and its past bills, ask, and save it. Earlier bills of the tax year for the same vendors go in `history`, each with its date.
2. Run `python3 "SCRIPTS/tds.py" bills --in tds-input.json --out tds.json`. Compare amounts, not rates, with the books: on a bill that crosses a limit (`whole_bill` false) the right amount is less than the rate on the whole bill. Each difference, `catch_up` and `review` row is shown; a correction is a proposal `tds-fix-<n>`.
3. **Deposit.** Run `tds.py deposit` with the month's lines, the salary tax and `books_payable` (the month's credit to the tax-withheld payable accounts, from the app's own account report, never added by you). `agrees_with_books` false: find the difference first. Show `checks` as written.
   - **Salary tax** is what the posted payroll withheld. When payroll runs here: `STATE check … --item journal:PAYROLL-<month> --save ENTITY/<month>/payroll/posted.json`, then `python3 "SCRIPTS/payroll.py" withheld --in …/posted.json --month <month>`. Not posted yet: pass `salary_pending: true`; the result is not final and the task stays open. When salaries are booked by journal, take the tax from that month's posted salary journals.
4. Show the amount to deposit by code, the total and the due date. After the user pays, save reference, date and amount in `tds-payments.json` and add `tds_deposit:<month>` to `ENTITY/compliance/done.json`; the bank line is coded in `/bank-and-recon code`.
5. **Quarter end:** statement data from the three months, one row per payment (payee, tax id, code, date, amount, tax, payment reference), salaries and others apart, as the table's `returns` names them; missing tax ids and references listed first. Show how much of each lower-rate certificate's limit is used and its end date.

## GST (task `close-month.gst`)

1. **Match.** The month's bills with tax from the app, and the portal's purchase statement the user downloads (read it with a script, never retype it). Run `python3 "SCRIPTS/gst.py" match --in gst-match-input.json` with the profile's `tolerance`. Show Matched, To check, Supplier has not filed, Not in the books, and the three credit totals. To check: the user decides which side is right. Not filed: one draft per supplier asking them to file, sent on yes. Not in the books: hand the list to `/ap-bills gather`. What to claim is the company's rule; none saved: propose matched rows only.
2. **Return.** The month's sales (drafts and voids left out; list any gap in invoice numbers), the purchases with credit status and reverse charge (each reverse-charge row confirmed by the user), and `opening_credit` = last month's `carry_forward` (first run: the portal's credit ledger from the user). Run `gst.py return --in gst-return-input.json --out gst-return.json`. Fix or confirm every `checks` and `no_itc` row.
3. **Tie to the books:** output tax by head and input credit used against the tax accounts' totals from the app's own report. Show any difference.
4. Show GSTR-1 and GSTR-3B figures, set-off, cash to pay and credit carried forward. List exports with no tax and whether their payment and proof are on file; warn when the export undertaking ends soon.
5. After the user files and pays: save references and dates, mark the periods done, and propose the set-off journal (`gst-setoff-<n>`, checked by `journals.py check`) for a yes.

## Income tax (on request, and before each advance tax date)

Run `python3 "SCRIPTS/advance_tax.py" estimate` with the year's profit (from `/reporting statements`, or a forecast or the user's figure as `projected_profit`), the company's adjustments, `company.entity_type`, credits (tax withheld by customers, advance tax paid up to `as_of`) and the table `SCRIPTS/<country>_entity_tax.json`. Show each step, every note, the instalment table and `pay_now` with its date. Say it is an estimate for planning. Never invent an adjustment.
