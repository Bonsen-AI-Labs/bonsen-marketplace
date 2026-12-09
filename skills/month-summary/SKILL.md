---
name: month-summary
description: Email a short summary of one month's invoices through Composio. Each invoice with its file link and whether it is matched, then the suspense list. Sent when a month is done, or when the user asks. Give YYYY-MM, else last month.
---

Follow the `composio` skill. Read only, except the one email.

**When:** at the end of `/push-to-crm <month>`; on the first scheduled run after a month ends (once, if `.finance/invoices/<month>/summary.json` is missing); or when the user asks.

**Settings:** `summary.to` (addresses) and `summary.from` (toolkit and account of a mailbox in Composio). Without `summary`, use `review.notify` and the email source with that address. No address: show the summary in chat and send nothing. Send only to those addresses, only through Composio, never a direct mail connector.

## Steps

1. **Invoices.** The month's records in `.finance/invoices/<month>/results.json` and `.finance/gather/results*.json`, one row per invoice. Leave out records excluded as not this company's.
2. **Match.** Read the accounting app once: each invoice's bill, the payments on it, and the bank and card debits up to 45 days after the month. An invoice is:
   - `Matched`: bill exists, and a payment or debit of the same amount (or amount less tax withheld, or `local.amount`).
   - `Part matched`: one of those missing or the amounts differ.
   - `Not matched`: none found.
   Never guess a match.
3. **Suspense list.** Invoices not matched, waiting for review or not in storage, and debits in the month with no bill or invoice (leave out own-account transfers and lines the app already categorized). One short reason each.
4. **Email.** Subject `<Month YYYY> invoice summary`. Body, nothing else:
   - One line: N invoices, M matched, S in suspense, total amount.
   - Invoices table: Vendor, Bill no., Date, Amount, File (linked, named by the storage app: SharePoint, Drive, Other), Match.
   - Suspense table: Item, Date, Amount, Reason.
   - The review workbook link, if any.
   No company details, no account numbers (last 4 digits at most), no attachments.
5. **Send and record.** Send with the `from` account. Save `.finance/invoices/<month>/summary.json` (sent time, to, counts, suspense list, result). Same counts and suspense as the last send: don't send again unless asked. In chat, one line: sent to whom, with the counts. A scheduled run says nothing.
