# GST match mode

Match the month's input tax credit in the books to what suppliers filed on the tax portal. The same steps serve any invoice-credit tax where a portal shows the suppliers' filings.

1. **Books.** Read the month's bills with tax from the accounting app: id, supplier, supplier tax id, invoice number, date, taxable amount, and each tax head. Bills with no tax are left out.
2. **Portal.** This plugin cannot log in to the tax portal. Ask the user for the month's purchase statement from the portal (the file as downloaded, JSON or spreadsheet). Read it with a script or the spreadsheet tool into rows of the same shape. Never retype it.
3. **Run** `python3 "SCRIPTS/gst.py" match --in ENTITY/<month>/tax/gst-match-input.json --out ENTITY/<month>/tax/gst-match.json`. `tolerance` comes from the profile, else 1.
4. **Show** in the format `review.format` says, one tab per group:
   - **Matched:** credit to claim.
   - **To check** (`amount_mismatch`, `probable`): both sides, and the difference.
   - **Supplier has not filed** (`books_only`): credit at risk. A bill with no supplier tax id is listed apart.
   - **Not in the books** (`portal_only`): a missing bill, or not this company's.
   Then the three credit totals from the result, as given.
5. **What to do with each group.** To check: the user decides which side is right; a wrong bill is corrected in the books by a proposal. Supplier has not filed: draft one email per supplier that asks them to file, with the invoice numbers; send only on yes. Not in the books: send the list to `/ap-bills gather` to find the invoices.
6. **What to claim** is the company's choice within the law: `tax-compliance.md` holds it (for example, matched rows only). No rule saved: propose matched rows only and ask.
7. **Status.** Task `tax-compliance.gst-match`: `done` when every row is matched or has a decision, `in_progress` with the counts otherwise.
