# Receipts mode

**Goal:** every money-in bank line of the month is matched to the invoices it pays and booked the way the company books receipts, after the user's yes. Never force a match.

## Match

1. **Receipts:** the uncoded money-in bank lines (id, date, amount, narration). Set `customer` only when the line or a payment advice names the payer for certain. **Open invoices** as in collect mode, with each customer's `aliases`. **Options** from the profile's `receipts`: `withheld_percents`, `max_bank_charge`, `max_invoices`; none saved means exact matches only.
2. **Foreign currency.** The receipt's `amount` and `currency` are the invoice's, from the payment advice; `settled_amount` is what reached the bank. The script returns the rate; never work one out.
3. Run `python3 "SCRIPTS/invoicing.py" receipts --in <input> --out ENTITY/<month>/receivables/receipts.json`.
4. Show three groups: Matched (with how: exact, less tax withheld, less bank charge), Needs your choice (every candidate), Not matched. A match never mixes customers or currencies. A named payer with no invoice that explains the amount is a choice, even when another customer's invoice has that amount. Not matched lines stay for `/bank-and-recon code`.

## Book

How a receipt is booked comes from `ar-billing.md`. No rule: show how the customer's last receipts were booked in the app, propose the same, and offer to save it. Show the debit and credit lines the first time a pattern is used; a repeat shows its precedent in one line.

- **Direct to the bank:** a customer payment against the invoices, at the script's rate, with tax withheld by the customer to its receivable account and a bank charge to its expense account.
- **Through a payment platform** (money collected abroad, paid out in the books' currency): from the platform's receipt or payment file, never from your own sums, take the foreign amount, the platform's rate and converted amount, its fee, the tax on the fee, any tax withheld on the fee, and the amount credited to the bank. Then propose, as one set:
  1. the customer payment into the platform's clearing account at the platform's rate (the converted amount), against the invoices; an exchange difference against the invoice rate is the app's own;
  2. a bill from the platform for its fee with its tax (and withholding where the company withholds on it), numbered with the platform's receipt number, paid from the clearing account, with the receipt file attached;
  3. a transfer from the clearing account to the bank for the credited amount, matched to the bank line.
  After the set, the clearing account should move by zero; show any residue and ask.

Save `proposals/receipts-<n>.json`, one item per receipt (key `receipt:<bank line id>`; a platform set adds `receipt:<id>:fee` and `receipt:<id>:transfer`). On yes: approve, then for each item check, write, read back, executed.

Task `ar-billing.receipts`: `done` when no money-in line of the month waits.
