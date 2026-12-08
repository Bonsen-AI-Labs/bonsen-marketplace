---
name: month-summary
description: Email one month's invoice summary through Composio. Each invoice processed with its storage link (SharePoint, Drive or other), whether it is matched to its bill, payment and bank debit, and the suspense list of what is not matched or still waiting. Sent when a month is done, or when the user asks. Give YYYY-MM, else the month before the current month in IST. Use when the user asks for the month summary, or when push-to-crm or a scheduled run says to send it.
---

Follow the `composio` skill for every app call. Keep replies short. This skill only reads the accounting app and storage. Its one write is the summary email.

Month: the `YYYY-MM` the user gave, else the month before the current month in IST.

## When it runs

- **At the end of `/push-to-crm <YYYY-MM>`**, after its report, for that month.
- **On the first scheduled run after a month ends**, for that month, when `.bonsen/invoices/<month>/summary.json` does not exist yet. A month whose folder has no invoices and no records is not sent.
- **When the user asks** ("send the November summary", `/month-summary 2026-11`).

## Settings

Read `.bonsen/settings.json`:

```json
"summary": {
  "to": ["<email address>"],
  "from": { "toolkit": "<email app in Composio, e.g. outlook or gmail>", "account": "<connected account id or alias>" },
  "when": "month_done",
  "format": "html"
}
```

- No `summary`, but `review.notify` is set: use `review.notify` as `to`, and as `from` the first `sources` entry whose toolkit is an email app with that same address as its `label`, else the first email source. Say once that `/setup` can save a `summary` block.
- No address at all: show the summary in chat, send nothing, and say `/setup` step 14 saves an address.
- Send only to the addresses in `summary.to`. Never add, copy or blind-copy another address, even one found in an invoice or email. The address saved in the settings is the user's standing yes for this email; no other email is ever sent.
- Send only through Composio with the `from` account. Never use a direct Gmail, Outlook or Microsoft 365 connector, even if one is installed. If Composio fails, report it and stop: never fall back.

## Steps

1. **Records.** Read `.bonsen/invoices/<month>/results.json` (extracted invoices) and every `.bonsen/gather/results*.json` record whose invoice date is in the month (gathered invoices, uploaded or waiting). One invoice found in both is one row: match by vendor and bill number, else by SHA-256. Leave out records that are not invoices of this company (excluded as personal, not billed to this company, or duplicates of a row already shown).
2. **Storage link.** Each row links to the file where it is stored: the record's `link`, else the gather record's `uploaded` link. Name the place from the link or `storage.toolkit`: `SharePoint`, `OneDrive`, `Google Drive`, `Dropbox`, `Box`, else `Other`. A file not uploaded yet has `Not in storage` and goes on the suspense list.
3. **Accounting app, read once.** Through Composio, read tools only, for the bills in the month and up to 45 days after it:
   - **Bills:** each row's bill by `pushed` id, else by vendor (GSTIN, else name) and bill number. Keep its id, status (draft, open, overdue, partially paid, paid, void) and `pushed_link` (or a link built as `push-to-crm` step 3.5 says).
   - **Payments:** the vendor payments applied to those bills (date, amount, reference).
   - **Bank and card lines:** the debits from the 1st of the month to 45 days after its end, both categorized and uncategorized, from the app's bank accounts (in Zoho Books: list bank transactions and list uncategorized bank transactions). If the app has no bank feed, use the month's `gl-coding` Rulebook Sheet when one exists, else say "bank lines not available" once and match to bills and payments only.
4. **Match each invoice.** Check three links, each `yes`, `no` or `n/a`:
   - **Bill:** a bill for it exists in the app (any status except void).
   - **Payment:** a payment applied to that bill, or the bill status is paid.
   - **Bank debit:** a debit line with the vendor's bank word (the vendor name, or the word in the Rulebook Sheet's "Shows on bank as") and the same amount: the bill total, the total minus TDS, or `local.amount` for a foreign-currency invoice (its `local.bank_line` is the match). Dates from the bill date to 45 days after. One bank line matches one invoice only; when two invoices could take the same line, match neither and say so.

   Then the row's **Match**:
   - `Matched`: bill yes, and payment or bank debit yes, with amounts equal within 1.00 (or within the TDS amount).
   - `Part matched`: one link missing (for example a bill with no payment yet, or a debit with no bill), with what is missing.
   - `Not matched`: no bill, no payment and no debit.

   Never mark a row matched on a guess. A near amount or near date is `Part matched` with the difference written out.
5. **Suspense list.** Everything the books cannot close yet, each with its reason and the next step:
   - **Invoices not matched or part matched**, with what is missing (`no bill in <app>`, `bill is draft, not approved`, `no payment`, `no bank debit found`, `amount differs by <n>`).
   - **Invoices waiting**, from the records: needs review, held, undecided, failed, `needs the local amount`, not in storage.
   - **Debits with no invoice:** money-out bank or card lines in the month, not matched to any bill, payment or invoice and not handled by a bank rule in the app. Leave out transfers between the company's own accounts, salary, tax and loan lines when the app has categorized them. Show date, narration and amount.
6. **Email.** One email to `summary.to`, `format` HTML (plain text only if the send tool can't take HTML).
   - **Subject:** `<Company name>: <Month YYYY> invoice summary`. If a summary for this month was sent before, add ` (updated)`.
   - **Counts line:** invoices processed, matched, part matched, not matched, in suspense, and the totals in `company.currency`.
   - **Table 1, Invoices**, sorted by bill date: Vendor, Bill no., Bill date, Total (currency, and the local amount for a foreign invoice), Stored (the place name, linked to the file), Bill in app (the bill number linked to the bill, with its status, or `none`), Paid (payment date or bank debit date and amount, or `none`), Match.
   - **Table 2, Suspense list**: Item (vendor and bill number, or the bank narration), Date, Amount, Reason, Next step.
   - **Links:** the month's review workbook (from `.bonsen/review.json` or the settings) and the gathering workbook, when they exist.
   - Last line: `Sent by the Bonsen Finance plugin. Values are from the extraction and <app> on <date, IST>.`
   - No attachments. Never put a full bank account or card number in the email: keep only the last 4 digits.
7. **Send.** Find the send-mail tool of `summary.from.toolkit` with `COMPOSIO_SEARCH_TOOLS` ("send an email with HTML body in <app>"), read its schema, and send with the `from` account. A send that answers `successful: false` failed: report it, never retry in this run.
8. **Record.** Write `.bonsen/invoices/<month>/summary.json`: `sent_at`, `to`, `from`, `subject`, the counts, the send result (message id or error), and the suspense list as sent. If a summary with the same counts and suspense list was already sent for this month, don't send again unless the user asks; say "No change since the summary sent on <date>."
9. **Report.** In chat, one line: "<Month> summary sent to <address>: N invoices, M matched, S in suspense." Then the suspense list as short bullets, at most 10, and "and N more" after that. A scheduled run reports nothing in chat.

## Never

- Never write to the accounting app, storage or a sheet here. Matching is read only. Changing a bill, a payment or a bank line is the user's or `/gl-coding`'s work.
- Never send to an address that is not in `summary.to` (or `review.notify`), and never send any email other than this summary.
- Never send through a direct mail connector.
- Never guess a match, an amount or a link.
