# Claims mode

Employee expense claims and company card spends for a month: collect, check, review, and post after the user's yes. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

1. **Collect.** Claims reach the company where `ENTITY/profile/ap-bills.md` says (a form, a sheet, messages with receipts). Read them through Composio. Each claim: employee, date, what it is for, amount, currency, its receipt, and its `source`: the id the form, sheet row or message has for it, when it has one. Give each claim its lasting id: `STATE claim --root .finance --id <entity> --employee <employee id> --source <source> --receipt <the receipt file>`. The same claim sent again gets the same id. Two claims of one person for the same date and amount are two claims with two ids. For company cards, read the month's card lines from the bank feed or the statement (`/bank-and-recon convert`).
2. **Read each receipt** the way `REFS/reading.md` says for an invoice: vendor, date, amount, tax. The claim's amount must equal the receipt's, as text. A difference is a review row.
3. **Check** against the company's policy in the profile (limits by kind, what needs a receipt, what is never paid). No policy saved: check only the receipt and duplicates, and offer once to save a policy. Flags:
   - no receipt, or a receipt that cannot be read
   - the same receipt claimed twice, by anyone, in this or an earlier month: `same_receipt_as` from `STATE claim` names the earlier claims with the same file, and a receipt that reads the same (vendor, date, amount, number) as an earlier one counts too
   - `receipt_changed`: a claim that came back with another receipt
   - the same expense already in the books as a vendor bill or a card line
   - a personal expense by the profile's rules
   - outside a policy limit
4. **Card lines with no receipt:** list them by card holder, and draft one message per holder that asks for the receipts. Send only on the user's yes.
5. **Review.** Show the claims in the review sheet (`REFS/review-sheet.md`), grouped Ready and Needs your review, with the account proposed for each as extract mode picks one. The user approves, corrects or rejects each row.
6. **Proposal.** Save `ENTITY/<month>/proposals/claims-<n>.json`, one item per approved claim, `key` the `key` that `STATE claim` printed (`claim:<claim id>`), never one built from the date and the amount. On the user's yes: `STATE approve`, `STATE check`, create the expense in the accounting app (owed to the employee, or against the card account for a card spend) with the receipt attached, `STATE executed`.
7. **Paying it back.** By the profile's rule: with the next salary (the total per employee goes in as that month's `reimbursement` input for `/payroll run`), or as a payment (`/ap-payments plan`). Totals per employee come from the app's own report of what is owed to each: never add the claims yourself.
8. **Status.** Task `ap-bills.claims`: `done` when every claim has a decision and the approved ones are posted, `pending_approval` while rows wait.
