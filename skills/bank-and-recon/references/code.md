# Code mode

Code a month's bank and card lines and post the approved ones. **A line that pays a bill is matched to the bill, never coded**: the bill already booked the expense, so coding the payment would count it twice.

## Inputs

- The month's lines: from the accounting app's bank feed, or a statement converted with `REFS/convert.md` (`--to generic`). Check the date order (day or month first) on a date after the 12th.
- The chart of accounts, open bills and open invoices up to the month end, and the bank rules the app already applies (lines those rules handle stay with the app).
- The coding rules in `ENTITY/profile/bank-and-recon.json`, a list of `{ "contains", "direction", "kind", "account", "status": "auto" | "review" }`, and the bank word for each vendor (`vendor_aliases`).
- The past 6 to 12 months of coded lines, the precedents.

## Rules

When no rules exist yet, learn them from the precedents by counting with a script, not by eye. Hold back the newest 1 to 2 months. Group the rest by the word the bank uses. One account in 90% or more of at least 3 lines: an `auto` rule. A split: a `review` rule to the most common account, with the split in its note, unless an amount range, direction or weekday explains it. The client's own words beat counted patterns, and "ask us" is always `review`. Then run the rules on the held-back months: `auto` lines must agree with the accountant's coding 95% or more, or the rules that miss become `review`. Show the rules and the score, and save them on yes.

Keep the accountant's past coding unless there is a clear reason to change it, and give the reason in Why.

## Match and code

Put the lines, open bills (with withholding tax), open invoices, rules and aliases in one JSON file and run `python3 "SCRIPTS/match.py" <file>`. Its `proposals` are the bill payments, invoice receipts and rule matches; its `open` lines need review with the reason it gives. Then check by eye what the script cannot judge: a refund goes back to the original charge's account, transfers and card payments are not income or expense, a weekend charge or an unusual amount needs review, and tax treatment is flagged, never stated.

A foreign-currency card charge pays its bill at the local amount; a separate markup or fee line is a bank charge. Foreign-currency customer receipts through a payment platform follow the company's method in its rules.

## Sheet and posting

Put every line in the month tab of the bank workbook (ground-rules' `references/review-sheet.md`). Fact columns: Date, Description, Amount, In/Out. The proposed booking is the bill or invoice it pays, or the account; the evidence is the past line it copies. Ready rows follow an `auto` rule or a precedent with nothing open.

On the person's yes, post the approved lines as a proposal (ground-rules): each line is categorised in the app's bank feed as the payment of its bills, the receipt of its invoices, an expense, a deposit or a transfer. If the user prefers an import, write `bank/journals.csv` (Journal No, Journal Date, Account Name, Debits, Credits, Description; two rows per line, debits equal credits, a transfer between own accounts once) and tell them to match the feed to it, never add.

After a month, list the lines where the accountant changed the account and suggest the smallest rule change. Next: `/bank-and-recon reconcile`.
