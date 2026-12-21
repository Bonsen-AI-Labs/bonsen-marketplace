# Summary mode

Email a short summary of one month's invoices (the month given, else last month): each invoice with its file link and whether it is paid, then the suspense list. Read only, except the one email.

Send to `summary.to` from the `summary.from` mailbox, through Composio only. With no address saved, show it in chat. A saved address is the user's yes for this email. It runs at the end of post, on the first unattended run after a month ends (once), or when asked.

1. **Invoices:** the month's records in `payables/results.json` and the gathered ones, leaving out excluded and personal ones.
2. **Match:** read each invoice's bill and its payments, and the bank and card debits up to 45 days after the month. `Matched` when the bill exists and a payment of the same amount (or net of withholding tax, or the local amount) does; `Part matched` when one is missing or amounts differ; else `Not matched`. Never guess a match.
3. **Suspense:** invoices not matched, waiting for review or not in storage, and debits of the month with no bill or invoice (not own-account transfers, not lines already coded), each with a short reason.
4. **Email:** subject `<Month YYYY> invoice summary`. One line of counts and the total, the invoices table (Vendor, Bill no., Date, Amount, File, Match), the suspense table (Item, Date, Amount, Reason) and the review workbook link. No account numbers beyond the last 4 digits, no attachments.
5. Save `payables/summary.json` (sent time, recipients, counts, suspense). Do not send the same counts and suspense again unless asked. In chat, one line: sent to whom, with the counts.
