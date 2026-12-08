---
name: run-invoice-extraction
description: Extract one month's vendor invoices from the user's storage into a reviewed table. Takes a month as YYYY-MM, else the current month in IST. Use when the user asks to run invoice extraction.
---

Follow the `invoice-sop` skill. Month: the `YYYY-MM` the user gave, else the current month in IST. Files already extracted are skipped. When this run was started by a schedule, nobody is there to answer: ask nothing, never push, and end as "Scheduled runs" in `invoice-sop`'s `references/review-sheet.md` says (that includes the `month-summary` email for a month that just ended).
