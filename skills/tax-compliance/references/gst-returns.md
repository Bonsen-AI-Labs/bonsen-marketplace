# GST returns mode

Work out the indirect tax return of a month or quarter: outward supplies, credit, set-off and cash to pay. `STATE` is `python3 "SCRIPTS/finance_state.py"`.

1. **Outward supplies.** Read the period's sales invoices and credit notes from the accounting app: number, customer tax id, kind (`b2b`, `b2c`, `export`, `exempt`), item code, rate, taxable amount, each tax head. Draft and void invoices are left out. Check the invoice numbers have no gap; list any gap.
2. **Credit.** The period's eligible credit by tax head comes from `ENTITY/<month>/tax/gst-match.json` and the claim rule in the profile. Match not done: run `gst-match` first.
3. **Opening credit** is last period's `credit_carried_forward` in `ENTITY/<previous month>/tax/gst-return.json`. First run: ask the user for the credit ledger balance on the portal.
4. **Reverse charge.** List the period's bills where the buyer must pay the tax (for example services from a supplier abroad), from the rule in `tax-compliance.md`. Each is a row for the user to confirm: never decide alone that reverse charge applies or not.
5. **Run** `python3 "SCRIPTS/gst.py" return --in ENTITY/<month>/tax/gst-return-input.json --out ENTITY/<month>/tax/gst-return.json`. Every line in `problems` is fixed in the books or confirmed by the user before going on.
6. **Tie to the books.** The outward tax by head must equal the period's credit to the output tax accounts in the books, and the credit used must not exceed the input tax accounts. Read both as totals from the app's own account report, never by adding lines yourself, and show any difference.
7. **Show:** the outward return figures (by kind, by customer, by item code), then the summary return: tax due by head, credit used from each head, cash to pay, credit carried forward. Say that a person files both on the portal and pays the cash.
8. **Exports with no tax charged.** List each export invoice with whether its payment arrived and whether the bank's proof of the receipt is on file. The profile holds the undertaking or bond number and its end date: warn when it ends soon.
9. **After the user files and pays:** save the filing references and dates, add the periods to `ENTITY/compliance/done.json`, and propose the set-off journal (output tax against input tax and the cash paid) as `gst-setoff-<n>`: check it with `python3 "SCRIPTS/journals.py" check`, post it only on the user's yes with `STATE approve`, `STATE check`, `STATE executed`.
10. **Status.** Task `tax-compliance.gst-returns`: `done` when filed and recorded, `pending_approval` when the figures are ready and the user has not filed.
