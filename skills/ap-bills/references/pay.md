# Pay mode

Which vendor bills to pay, and telling vendors what was paid. This plugin never moves money: it gives a list and a payout file, and a person pays from the bank.

## Plan

As of a date (default today) for a window (default 7 days, or `horizon_days` in `ENTITY/profile/ap-bills.json`).

1. **Input** for `python3 "SCRIPTS/payment_list.py" plan` (its header has the shape): every open bill from the app (drafts are not payable: count them); vendor facts from the profile's `vendors` (`class` for a small-supplier rule, `agreed_days`, `hold`, `payout` with name and last four digits only); the country's small-supplier limit when the profile holds one (`small_supplier`); tax still to withhold per bill (from the bill, else `tds.py bills`); `cash_available` (the bank balance in the books; say when the account is not reconciled to that date) and `keep_cash`.
2. **Currency.** Amounts are in the paying account's currency. A foreign bill is planned only with `settlement_amount`, the amount the user confirmed will pay it. Never work out a rate.
3. A vendor with open bills and no `class`: ask once whether it is a registered small supplier and save the answer. Never guess.
4. Delete any older `payables/payout.csv`, then run `plan --in … --out ENTITY/<month>/payables/payment-plan.json`.
5. **Show** in the review sheet: Pay now, Short of cash, Later, On hold, Needs an amount. Small suppliers past the legal limit first. Totals per currency, never added across currencies, and every `alerts` line as written.
6. **Approval.** The user picks rows; a profile rule naming a second approver above an amount is shown apart. Only then save `{"plan": <saved plan>, "approved": [<bill ids>]}` as `payables/payout-input.json` and run `payment_list.py export --in <it> --csv ENTITY/<month>/payables/payout.csv`. It writes only those rows and refuses any the plan did not offer to pay. No yes: no file. The user adds bank details in their bank's bulk payment screen.

Payments are matched to bills when the bank line is coded (`/bank-and-recon code`). Task `ap-bills.pay` is optional in the close.

## Advice

After payments are in the books: one draft per vendor with date, amount paid, bank reference and each bill covered with tax withheld, copied from the payment record. Use the vendor's email from the app; none, ask. Show drafts and addresses, send only on a yes, then save the dates covered in `ENTITY/payables/advice.json`.
