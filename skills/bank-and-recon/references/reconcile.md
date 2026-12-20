# Reconcile mode

Claude prepares. A person reviews and signs off. Read only: nothing goes into the books without the user's yes in this conversation.

Run per account, per month. Give the account and YYYY-MM, else ask.

## Step 1: Gather

Never guess a number. Missing input: ask.

- **Statement:** the bank or card statement for the month (PDF, CSV or Excel the user gives), with opening and closing balance. The app's bank feed is not a statement: it cannot prove the balance.
- **Never retype numbers.** Read the statement with the convert mode's script (`REFS/convert.md`) (`generic` format) where it supports the bank. Match with `SCRIPTS/match.py` and prove the balance with `SCRIPTS/proof.py` (Steps 2 and 4).
- **Books:** from the accounting app, the account's balance at month end and every entry in the month (categorized and uncategorized).
- **Last month's reconciliation:** its closing balances and open items, if any.
- **Rulebook Sheet** for the month, if any: its bill matches and coded lines.
- **Settings:** the materiality level (one amount, in the user's currency) and the review thresholds below. Save them in `ENTITY/settings.json` under `recon` and don't ask again.

## Step 2: Match

1. **Opening check.** Statement opening = last month's statement closing. Books opening = last month's books closing. A gap is an item to investigate.
2. **One to one.** Pair each statement line with one book entry: same amount, same direction, date within 3 days (5 for cards). Bill and invoice payments first: run `python3 "SCRIPTS/match.py" <file>` with the lines, open bills and open invoices, as the code mode does. Several candidates: pair by narration; still several, leave open. Never pair one line twice.
3. **Foreign currency.** A bill in another currency matches the main local-currency debit. A separate fee or markup line on the card (a few days later) is a bank charge, not part of the bill.
4. **Buckets.** Every line not paired goes in one: **amount break** (same item, amounts differ), **timing break** (pairs, but outside the date window or across the month end), **bank only**, **books only**, **duplicate** (one item booked twice), **other** (fits none of these, or the cause is unknown). An **other** item is always type Investigate and still gets a one-line reason.

## Step 3: Classify

Give each open item a type. The type decides the action.

| Type | Examples | Action |
|---|---|---|
| Timing | Cheque issued not cleared, deposit in transit, entry waiting for approval | None. Must clear in 1–5 business days. |
| Needs entry | Bank charge, interest, fee or markup not booked, wrong amount or account, duplicate, missing entry | Propose an entry. |
| Investigate | No clear cause, other bucket, disputed, old, same gap every month | Find the cause, write it down, escalate. |

Add a likely cause to each: timing, FX, fee, duplicate, missing entry, wrong account, data error. A cause is a lead, not a fact. Test it: FX when the foreign amount agrees and the local amount does not; fee when the gap is a few percent with tax on it; duplicate when the same amount, date and narration show twice.

## Step 4: Prove the balance

```
Balance per statement
+ deposits in transit
- outstanding payments
± bank errors
= Adjusted bank balance

Balance per books
+ credits not booked (interest, refunds)
- charges not booked (fees, markup)
± book errors
= Adjusted book balance

Difference                          must be 0.00
```

Run `python3 "SCRIPTS/proof.py" <file>` with `statement_opening`, `statement_closing`, `books_balance`, the statement `lines` and each open item with its `type` (`deposit_in_transit`, `outstanding_payment`, `bank_error`, `credit_not_booked`, `charge_not_booked`, `book_error`). It also checks the lines add up from the opening to the closing balance. `ok: false` (exit 1), or any difference that is not 0.00: the month cannot close. Say so.

## Step 5: Age and escalate

Age each open item from its first date. Carry it to next month with that date, never as new.

| Age | Status | Action |
|---|---|---|
| 0–30 days | Current | Watch |
| 31–60 | Ageing | Find why it has not cleared |
| 61–90 | Overdue | Escalate to the reviewer |
| 90+ | Stale | Escalate to the owner: write off or adjust |

Also escalate: one item above the review limit, total open items above materiality, any unexplained difference, and the same item type in 3 months in a row (fix the process, not only the item). Compare total open items with last month and say if it grew.

## Step 6: Output

- Tables go in the review format from the settings (`review.format`; order in `ap-bills`' `references/review-sheet.md`, "Formats"): the host's native spreadsheet artifact first, else the user's sheet app, else an `.xlsx`. Never a file when a native sheet works.
- A **Recon** tab in the month's Rulebook Sheet (else a new Sheet titled `<Account> – Reconciliation – YYYY-MM`): the balance proof, then one row per open item: Item, Date, Amount, Bucket, Type, Cause, Age, Action, Owner.
- A **Proposed entries** tab: one row per Needs entry item and per fix to an existing entry, showing how it will be booked (date, accounts, debit, credit, tax, precedent). Columns first: Group, Approval (dropdown: Approve, Change, Hold, Reject), Date, Item, Amount, Bucket, then the booking, Why in this group, Precedent, Note.
- **Group** each row, ready rows first, so the user can approve a whole group at once:
  - **Ready to approve:** matches a bill or invoice at the same amount, or follows a precedent for the same counterparty and kind, with no open question.
  - **Needs your review:** any question for the user, no document above materiality, no precedent, business or personal unclear, an amount break, a bill on hold, or a guessed tax amount.
  - Put the reason in Why in this group, in one line. Never leave a question in a ready row.
- Open items from past months the user must clear with others go in an **Issues** tab.
- Preparer, reviewer and date at the top. The person who books the account should not be the one who signs off its reconciliation.
- Save the result (balances, open items) as `ENTITY/<YYYY-MM>/bank/recon-<account>.json`, for next month.
- **Needs entry** items: bank only lines go to the code mode. Other entries go in the code mode's journal import file, only after the user approves each one.

## Step 7: Tell the user

First set the close status as the skill's "Every run" says: task `bank-and-recon.reconcile.<account>`, `done` when the difference is 0.00 and nothing is escalated, else `blocked` with the reason in the note.

One line first: matched N of M lines, difference X, open items K (total). Then the escalated items, then the proposed entries. Don't state tax treatment as fact: flag it.

## Other accounts

The same steps work for:

- **GL to subledger:** the payables (or receivables) control account against the open bills (or invoices) total at month end. Usual causes: manual journal to the control account, bill not yet posted, posting timing.
- **Between own entities:** entity A's receivable from B against B's payable to A. They must net to zero. Usual causes: booked by one side only, different FX rates, different cut-off.
