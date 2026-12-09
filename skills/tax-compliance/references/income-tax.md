# Income tax mode

Estimate the business's income tax for the year from the books, and the advance tax instalment due next.

1. **Profit.** Take the year-to-date profit before tax from `/reporting-fpa statements` for the last closed month (`profit_before_tax.year_to_date`), and the count of months it covers. A full-year forecast from `/reporting-fpa forecast`, or the user's own figure, is better: use it as `projected_profit` when there is one.
2. **Adjustments** between the books and the tax rules are the company's: `ENTITY/profile/tax-compliance.json` → `income_tax.adjustments` (each with a description and how its amount is found), losses brought forward, the entity type, and the rate when the table has none. A rule the script cannot follow is listed with `Not automated`. Never invent an adjustment: an estimate with none says so.
3. **Credits.** Tax that customers withheld this year: the balance of its receivable account in the books. Advance tax already paid: each payment's date and amount, from the books.
4. **Run** `python3 "SCRIPTS/advance_tax.py" estimate --in ENTITY/<month>/tax/income-tax-input.json --out ENTITY/<month>/tax/income-tax.json` with the table `SCRIPTS/<country>_entity_tax.json` unless the profile has its own.
5. **Show:** projected profit and how it was found, each adjustment, taxable income, tax, surcharge, cess, credits, net tax, the instalment table, and `pay_now` with its due date. Every note in `notes` is shown as written. Say plainly that this is an estimate for planning.
6. **A person pays** the instalment on the tax portal. After that, save the payment reference, date and amount, add the instalment to `ENTITY/compliance/done.json`, and the bank line is coded to the advance tax account in `/bank-and-recon code`.
7. **Year end.** The return itself is prepared and signed by a person who is allowed to. Offer the data for it: the year's statements, the adjustments, the tax withheld by customers by customer, the advance tax paid, and the fixed asset schedule from `/close-month adjust`.
