# Extract mode

Read every invoice of a month from the storage folder, check it, code it to an account, and put it in the review sheet. Nothing is written to the accounting app here.

1. **Files.** List the month's folder and its sub-folders in storage (`storage.layout` says how a month is found). Sync the sheet first (ground-rules' `references/review-sheet.md`), then skip every file already in `results.json` or in the sheet. Keep each file's name, size and link.
2. **Books, read once.** Read the vendors, the bills of the last 12 months (any status) and the whole chart of accounts. A read that fails twice is reported, never treated as empty.
3. **Extract.** Download each new file into `payables/files/`. Give each to two readers on the smallest model, the extractor (`REFS/extractor.md`) and the verifier (`REFS/verifier.md`), with the field list in `REFS/schema.md`. Each gets only the PDF path and its output path; the verifier never sees the extraction.
4. **Check.** Every problem is a flag on the record:
   - `mismatch: <field>` when the two readers differ on a critical field (text ignoring case and spaces, amounts within 0.01).
   - `totals don't add up` when subtotal plus tax is more than 1.00 from the total.
   - `check tax id` when the vendor tax ID has the wrong shape for the country.
   - `vendor unclear` when several vendors in the books match (tax ID first, then the normalised name). No match is not a flag: posting proposes a new vendor.
   - `duplicate` (with `duplicate_of`) when another record or a bill in the books has the same vendor and bill number.
   - `foreign currency: <code>` when the currency is not the books' currency.
   - `low confidence: <field>` below 0.9 on a critical field or the vendor name, or a must-have field (vendor, bill number, date, total) not read.
5. **Code.** Choose the account from the whole chart, the first source that answers:
   - a company rule for the vendor or the line text (`ENTITY/profile/ap-bills.md`, or the bank rulebook);
   - the vendor's past bills: one account on 90% or more of at least 3 bills;
   - else your reading of the lines, which always needs review.
   An account can be a fixed asset. Above the asset limit in the company's rules, a durable item needs review as `asset or expense?`. Save `gl` with the account, its id, the source, `sure`, and at most 3 likely options with a reason each.
6. **Foreign currency.** Find the bank or card debit for the vendor from the bill date to 7 days after. One clear match: save `local` (amount debited, rate = amount / total, bank line, date). None or several: ask for it in the sheet. Never use a market or guessed rate.
7. **Save** the records in `results.json` (`REFS/results.md`), with the extraction and verification inline.
8. **Sheet.** Add every new invoice to the month tab. Fact columns: File, Vendor, Tax ID, Bill number, Bill date, Subtotal, Tax, Total, then the rest of the extraction in hidden columns. Ready rows are clean and coded with `sure: true`; every other row needs review. The Accounts list is the whole chart. In chat: the link and one line of counts (new, needing review, skipped, duplicates, failed).

Next: `/ap-bills post <YYYY-MM>`.
