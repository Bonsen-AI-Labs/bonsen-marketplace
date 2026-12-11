# Plan mode

Build the payment list as of a date (default today) for a window (default the next 7 days, or `horizon_days` in the profile).

1. **Unpaid bills.** Read every open bill from the accounting app (operation: open bills): id, vendor, bill number, bill date, due date, balance. Draft bills are not payable: count them and say so.
2. **Vendor facts**, from `ENTITY/profile/ap-payments.json` → `vendors`: `class` (for the small-supplier rule), `agreed_days`, `hold`, `payout` (name and the last four digits of the account only). A vendor with unpaid bills and no class: ask once whether it is a registered small supplier, and save the answer. Never guess a class.
3. **Legal limit.** When the company's country sets a payment limit for small suppliers, the profile holds it as `small_supplier` (for India: at most 45 days with a written agreement, 15 days without, for micro and small enterprises). No such rule: leave it out.
4. **Tax to withhold.** For each bill, the tax still to take off at payment: from the bill in the books when it shows tax withheld, else from the month's `ENTITY/<YYYY-MM>/payables/tds.json`. A bill already net of the tax gets 0.
5. **Cash.** `cash_available` is the bank balance in the books on the date, read from the trial balance or the bank account. Say when the bank account is not reconciled to that date. `keep_cash` comes from the profile. The user can give another figure.
6. **Run** `python3 "SCRIPTS/payment_list.py" plan --in ENTITY/<YYYY-MM>/payables/payment-input.json --out ENTITY/<YYYY-MM>/payables/payment-plan.json`. The plan is a list to read. It makes no file for the bank.
7. **Show** in the format `review.format` says, four groups: **Pay now**, **Short of cash**, **Later**, **On hold**. Columns: vendor, bill number (linked), bill date, pay by, days overdue, balance, tax to withhold, amount to pay, why. Then the totals and every line of `alerts` as written. A small supplier past the legal limit is shown first and marked.
8. **Approval.** Ask which rows to pay. A profile rule that names a second approver above an amount: show those rows apart and say whose yes they need. Only then make the payout file: save `{"plan": <the saved plan>, "approved": [<the id of each bill the user said yes to>]}` as `ENTITY/<YYYY-MM>/payables/payout-input.json` and run `python3 "SCRIPTS/payment_list.py" export --in <that file> --csv ENTITY/<YYYY-MM>/payables/payout.csv`. It writes exactly those rows and refuses a bill the plan did not offer to pay. No yes, or a yes to no row: no file. Tell the user the file is for their bank's bulk payment screen, and that they add the bank details there.
9. **Status.** `done` when the user approved a list or nothing is due, `pending_approval` while the list waits, `blocked` with the reason when cash is short for a small supplier past its limit.

After the user pays, the bank lines are matched to the bills in `/bank-and-recon code`. Offer `/ap-payments advice` then.
