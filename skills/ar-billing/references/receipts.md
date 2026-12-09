# Receipts mode

Match money received in the bank to unpaid invoices, and record each customer payment after the user's yes. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

1. **Receipts.** Read the bank lines not yet coded that are money in (operation: bank lines not yet coded), for the accounts in the settings. Each is a receipt: id, date, amount, narration.
2. **Open invoices,** as in collect mode. Add each customer's `aliases` from the profile (the names a bank narration uses for it).
3. **Options from the profile** (`ar-billing.json` → `receipts`): `withheld_percents` (tax a customer may take off, as a percent of the invoice), `max_bank_charge`, `max_invoices`. None saved: exact matches only.
4. **Foreign currency.** When the invoice is in another currency than the bank account, the receipt's `amount` is in the invoice's currency and `settled_amount` is what reached the bank. Take the invoice-currency amount from the payment advice the user or the payment platform gives. Never work out a rate yourself: the script returns it.
5. **Run** `python3 "SCRIPTS/invoicing.py" receipts --in <input> --out ENTITY/<YYYY-MM>/receivables/receipts.json`.
6. **Show** three groups: **Matched** (receipt, customer, invoices, how: exact, less tax withheld, less bank charge), **Needs your choice** (the candidates), **Not matched**. A match that rests on a deduction says so.
7. **How it is booked** comes from `ar-billing.md` (for example: straight to the bank account, or through a clearing account for a payment platform with its fee as a separate bill). No rule saved: show how the last receipts from that customer were booked in the app and propose the same. Show the entry before anything is written.
8. **Proposal.** `ENTITY/<YYYY-MM>/proposals/receipts-<n>.json`, one item per receipt, `key` `receipt:<bank line id>`. On the user's yes: `STATE approve`, `STATE check`, record the customer payment against its invoices (amount, date, account, tax withheld by the customer to its receivable account, bank charge to its expense account, the rate the script gave), read it back, `STATE executed`.
9. **Not matched** receipts stay uncoded for `/bank-and-recon code`. Never force a match.
10. **Status.** Task `ar-billing.receipts`: `done` when no money-in line of the month waits, `pending_approval` while matches wait for the user's yes.
