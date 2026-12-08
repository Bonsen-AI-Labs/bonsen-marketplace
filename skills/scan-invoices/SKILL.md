---
name: scan-invoices
description: Manually scan the user's connected mailboxes, chats and notes for vendor invoices over a period they choose (a month, a range, "last 3 months"), then gather them into their storage folder. Asks for the period when none is given. Use when the user asks to scan for invoices, or runs /scan-invoices.
---

A manual scan is `gather-invoices` over a period the user picks. Follow the `gather-invoices` skill for everything except what is below.

## Period

Take it from what the user typed with the command: a month (`2026-10`, "October"), a range (`2026-04-01 to 2026-09-30`, "since 1 Oct"), or a phrase ("last 3 months", "this financial year"). Resolve phrases from today's date in IST and say the exact dates you will scan.

If the user gave no period, ask before anything else, with your question tool or a short numbered list, and wait:

1. This month
2. Last month
3. Last 3 months
4. This financial year (April to today)
5. A period I'll type

Never default to a period silently. A scheduled run doesn't use this skill: schedules run `/gather-invoices`.

If the period is longer than 12 months, say how many messages and files that could mean and ask to confirm or narrow it.

## What differs from `/gather-invoices`

- **Always interactive.** Ask the one upload question as `gather-invoices` step 9 says. `gather.auto_upload` does not apply: this is a manual run.
- **Window.** Search each source from one month before the period's start to the period's end, since an invoice often arrives after its date. Keep only invoices whose invoice date falls inside the period (the received date, flagged `review`, when no date can be read). Count the others as `outside period` and leave them alone: not uploaded, not in the sheet.
- **Report.** Open the report with the exact dates scanned and the per-account table, plus `outside period` and the counts `gather-invoices` gives.
- **Next.** After the scan, "Next: `/run-invoice-extraction <YYYY-MM>` for each month you want extracted."
