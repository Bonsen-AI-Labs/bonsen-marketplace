# Reconcile mode

Prove that one account's statement balance equals the books at the month end, and list every open item with its cause. Run per account and month.

## Inputs

- The statement for the month, with its opening and closing balances. The app's bank feed is not a statement. Read it with `REFS/convert.md` where the bank is supported.
- From the books: the account's balance at the month end and every entry in the month, coded or not; open bills and invoices.
- Last month's result, `bank/recon-<account>.json`. **Start from the last month that reconciled:** if the opening balances do not agree with it, reconcile the earlier months first, since this month cannot close on an unexplained opening gap.
- The materiality level and review limit, saved in the settings under `recon`.

## Match

Pair each statement line with one book entry: same amount and direction, within 3 days (5 for cards). Bill and invoice payments go through `match.py`, as in code mode. Never pair one line twice. Every line left goes in one bucket: amount break, timing break, bank only, books only, duplicate or other. Then look for these, which the books often hide:

- **Booked twice:** a bill that is also booked as an expense from the bank line.
- **Not applied:** an open bill with a vendor payment of the same amount that is not linked to it.
- **Small differences** under the tolerance: propose a round-off on the bill so it closes.

## Classify and prove

Each open item gets a type: **timing** (clears in a few days, no action), **needs entry** (a fee, interest, a missing or wrong entry, a duplicate: propose the entry), or **investigate** (no clear cause; escalate). Give a likely cause and test it: FX when the foreign amount agrees and the local one does not; a fee when the gap is a few percent with tax on it.

Run `python3 "SCRIPTS/proof.py" <file>` with the statement opening and closing, the books balance, the lines and each open item with its type. It checks the lines run from opening to closing and that the adjusted balances agree. Any difference other than 0.00 means the month cannot close.

Age each item from its first date and carry it forward with that date. Escalate items over 60 days, any item above the review limit, open items above materiality in total, any unexplained difference, and the same kind of item three months running.

## Output

In the bank workbook (ground-rules' `references/review-sheet.md`): a **Recon** tab with the balance proof and one row per open item (Item, Date, Amount, Bucket, Type, Cause, Age, Owner), and each proposed entry as a review row with its debit and credit lines. Items others must clear go to the Missing tab. Save the balances and open items in `bank/recon-<account>.json`. Proposed entries are written only on the person's yes, as code mode posts.

Status: `done` when the difference is 0.00 and nothing is escalated, else `blocked` with the reason. Tell the user in one line: lines matched, difference, open items and their total; then what is escalated.

The same steps reconcile a payables or receivables control account against its open bills or invoices, and two own entities' balances with each other, which must net to zero.
