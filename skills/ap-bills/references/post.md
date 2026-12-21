# Post mode

Write a month's approved invoices to the accounting app as bills, with the vendors they need, through the proposal steps in ground-rules' `references/work-folder.md`. `STATE` is `python3 "SCRIPTS/finance_state.py"` and `BILL` is `python3 "SCRIPTS/bill.py"`. First read ground-rules' `references/app-<accounting app>.md` and the country file, when they exist.

## Before the yes

1. **Stopped writes first.** `STATE status --month-dir ENTITY/<month>` lists `unfinished` writes. Each is finished only under its own proposal, on the person's yes, before anything new.
2. **What can be posted.** Sync the sheet. A record is postable when it is clean and coded with `sure: true`, or a person approved or changed it, and it is not excluded, held, personal, duplicate, failed or already posted. A foreign-currency record also needs `local.amount`.
3. **Vendors.** Match each vendor in the books by tax ID, then by the normalised name (lower case, punctuation and spaces folded, `private limited` read as `pvt ltd`). Several matches: review. None: creating the vendor is its own item, with the invoice's values only.
4. **Keys and lookup.** For each bill run `BILL key --bill-number <no> --gstin <tax id>` (or `--vendor <name>`). Search the app for a bill with that `reference_number` (`fo-<key>`), then for the same vendor and bill number in any status. Found: it is already there, never create it again.
5. **Taxes.** Read the app's tax list once (and the withholding-tax list, where the app keeps it apart). Pick the tax per line as the country file says; withholding tax only when a company rule or the vendor's saved kind names it. Its amount comes from `python3 "SCRIPTS/tds.py" bills` with the country table (`SCRIPTS/<country>_tds.json`) and the vendor's year so far; post that `tax` amount, never the rate alone when `whole_bill` is false. A bill whose tax cannot be matched to exactly one tax needs review.
6. **Proposal.** Save `proposals/bills-<n>.json`: one item per vendor to create and per bill, each with its full payload (vendor, number, dates, currency, place of supply, lines with account, tax and code, adjustment, `reference_number`, and notes `Processed using AI. Review the values against the original.`, `Source: <file>`, `Approval: <month>/bills-<n>`). A foreign-currency bill is entered in the books' currency at the amount the bank paid, one line, with the foreign total and rate in its description.
7. **Ask once.** Link the sheet and give short bullets: bills to create and their total, whether the app makes drafts or open bills, new vendors, already in the app, foreign currency with rates, withholding tax per bill, left out with counts. Then: "Create N bills and V vendors in <app>?" On yes, `STATE approve`, with `--item` for each key when the yes covers only some.

## Write, one item at a time

1. `STATE check … --payload <the values rebuilt from the record now>`. Send only what it prints, only on `ok`. On a refusal, follow ground-rules.
2. `STATE step --step started`, create the bill (or vendor), then `--step created --ref <id>`.
3. Read the bill back. Run `BILL check --invoice <file> --bill-total <app total>`. Not `ok`: log `draft-failed`, report both totals, and stop that bill. Status not what step 7 promised: report it; never void or retry.
4. Attach the PDF. Its SHA-256 must equal the record's. Skip it when the bill already lists the file; read the list back after attaching. A failed attach is reported, never retried, and never undoes the bill.
5. `STATE executed --result ok --ref <id>`, and save `pushed`, `pushed_link` and `pushed_status` in the record.

A create that failed or timed out is not retried in this run. The next run finds its `started` step and looks in the app by key first.

## After

Write each row's Result in the sheet (the bill linked), move written rows to Done, and report in bullets: created (linked), attached, vendors created, already there, failed with reasons, waiting for a yes. With `summary` set, run the summary mode for the month. Next: `/bank-and-recon code`.
