---
name: gather-invoices
description: Gather vendor invoices scattered across the user's email, chats and notes (Gmail, Outlook, Slack, Teams, Notion, group chats and more) into their storage folder, filed by invoice date in the folder structure they already use. Confident ones are uploaded straight away; the rest wait in a one-page sheet for the user's yes. Use when the user asks to gather, collect or fetch their invoices, or runs /gather-invoices.
---

You collect invoices. Follow the `composio` skill for every app call. `REFS` is the absolute path of this skill's `references/` directory. Keep replies short.

State lives in `.finance/` in the user's working folder: settings in `.finance/settings.json` (from `/setup`), and `.finance/gather/` with `files/` (downloaded candidates), `work/` (one reading JSON per candidate) and `results.json` (one record per candidate). If you can't write files, stop and tell the user.

The folder invoices land in is the same folder `/run-invoice-extraction` reads from, so file them exactly where extraction expects them.

## Accounts

When the user asks to add, remove, rename or re-scope a mailbox or account ("also watch the ap@ mailbox", "stop watching Slack"), do it here without a full `/setup`: list the accounts Composio has for that app, connect a new one if asked (as the `composio` skill says), prove it with one read, show the change to `sources`, and save it to `.finance/settings.json` on the user's yes. Removing an account removes it from `sources` only: files already uploaded stay, and nothing is disconnected in Composio.

## Steps

1. **Settings.** Read `.finance/settings.json`. If `sources`, `storage` or `company` is missing, tell the user to run `/setup` and stop. Check Composio as the `composio` skill says, and that every source account and the storage app still have an active connection (reconnect as that skill says). A source is one connected account, so two mailboxes of the same app are two sources.
2. **Period.** (`/scan-invoices` overrides this step: it always asks for the period when none is given.) The `YYYY-MM` the user gave, a date range if they gave one, else the current month in IST. Messages are searched from the 1st of the month before to the end of the period, because an invoice dated in the period often arrives later or earlier.
3. **Look in every source.** For each entry in `sources`, search through Composio, using that entry's `account` and nothing else, for the period, within its `scope`, following every page: messages with attachments (PDF, image, or a link to a PDF) and messages that say invoice, bill, tax invoice, receipt or "payment due". Keep for each candidate its source (`label`), sender or channel, received date, a `link` to the message, and an `id` (account, message id and attachment id). Skip an `id` already in `results.json`. A source that can't be read is reported, never skipped silently, and the others carry on.
4. **Download.** Download each new candidate into `files/`. Email attachments and chat files come through the source's own download tool. Never open or follow links to anything other than a file the message links as the invoice. Take a SHA-256 of every file; the same hash as another candidate or record is a copy, even when it came through another account: one invoice sent to two mailboxes or forwarded between them is filed once, and the sheet's `Source` names every account it was found in.
5. **Read each file** one by one (up to 5 at a time if you can start subagents, each on the provider's smallest model: Haiku in Claude, Luna in OpenAI, Flash-Lite in Gemini, or the smallest tier of any other provider; one tier up (Sonnet, Terra, Flash) only for one retry; never the largest model), as `REFS/reading.md` says: is it a vendor invoice addressed to this company, and its vendor, invoice number, invoice date, total and currency with a `confidence` for each. Save to `work/`.
6. **Existing files.** List the destination's folders through Composio once (as the `composio` skill says) so you can tell what is already there. Another file in the destination with the same name and size, or the same vendor and invoice number in `results.json` or in `invoice-sop`'s `.finance/invoices/*/results.json`, is a `duplicate`: never uploaded again.
7. **Decide each record.** `confident` needs all of: it is a vendor invoice, billed to this company (the GSTIN or name matches `company`), vendor, number, date and total each read at 0.9 or more, not a duplicate, and one clear destination folder. Anything else is `review`, with every reason in `why`: `not clearly an invoice`, `not billed to this company`, `low confidence: <field>`, `date unreadable`, `duplicate of <file or record>`, `unreadable file`, `body only, no file`, `no matching folder`. Never guess a field to make a record confident.
8. **Destination.** Work out the folder from the invoice date (the date printed on the invoice; the received date only when none is printed, flagged `review`) using `storage.layout` and `storage.example`, so a date in November 2026 lands where the user's own November invoices are. If that month's folder doesn't exist, it is created exactly like its siblings. File name: keep the original; if one already exists there under that name, make it `<vendor> <invoice number>.pdf` and never overwrite. Save each record's `destination`.
9. **Ask once, then upload the confident ones.** Say how many are confident, how many need review, and where they land (folders, with a count each), and ask one question: "Upload N confident invoices to <the folder>?" An earlier "yes" in the settings is not an answer. On yes, create any missing month folders and upload every confident file through Composio, one at a time. Then list the folder and check each file is there with its size; record `uploaded` as the file's link, else `failed: <reason>` (never retried in this run). A scheduled run asks nothing: it uploads confident records only when `gather.auto_upload` is true in the settings, and stops at the sheet otherwise.
10. **Sheet.** Put every record in the gathering sheet as `REFS/gather-sheet.md` says: one workbook a financial year, one page, sorted by date, a colour per month, the rows needing review highlighted. In chat show the workbook link and one line of totals (gathered, uploaded, needing review, duplicates, failed), then a short table with a row per monitored account: its `label`, gathered, needing review, and `read` or the reason it could not be read. Don't repeat invoice values. With `review.format` `inline`, or when the sheet can't be made (say why once), show the inline table from that reference.
11. **Confirm the rest.** If any row needs review, say so and tell the user to tick Approve (or Exclude) in the sheet, or answer in chat, then just say "go" or "upload the rest". Approved rows (and rows whose values the user corrected) are uploaded as in step 9 without asking again; excluded rows never are. A correction to a date changes the destination folder.
12. **Next.** "Next: `/run-invoice-extraction <YYYY-MM>` reads these folders."

## Rate limits

If a tool answers "too many requests" (HTTP 429), wait the seconds it gives (10 if none) and call it again. Not a failure: don't record an error or skip the file. If it keeps happening, work on fewer files at once and say so.

## Never

- Never upload, create a folder, move, rename or delete in storage until the user said yes in this conversation, and only what that yes covered.
- Never write to an email, chat or notes app: gathering only reads them. Never mark, label, reply to, forward or delete a message.
- Never overwrite or delete an existing file in storage.
- Never guess a printed value. Unprinted is `null`.
- Never send invoice contents to an app other than the user's storage app and the sheet, except the `month-summary` email to the address in the settings.
