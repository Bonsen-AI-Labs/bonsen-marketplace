# Review sheet

Where the user reviews invoices instead of reading a table in chat. One workbook per financial year, one tab per month, so scheduled runs and later visits all land in the same place.

## Formats

`review.format` in the settings, chosen in `/setup`. Use the first the tool can do:

1. **`sheet`**: a spreadsheet the tool makes and shows itself. In Claude, a Claude sheet. In ChatGPT, or any tool that can make and show an `.xlsx` file, an `.xlsx` (keep a copy in `.bonsen/review/`).
2. **`app`**: a spreadsheet in an app connected through Composio (Google Sheets, Excel). Made and edited as the `composio` skill says.
3. **`inline`**: the table in chat, as in "Inline table" below. Nothing else changes.

Use dropdowns and row highlighting wherever the format supports them. If it supports neither, the `Review?` and `Why` columns still carry the same information.

## The workbook

Title `Bonsen Invoices – FY 2026-27` (the financial year, April to March, that the month falls in). Find it in the saved link in `.bonsen/review.json` (`{ "FY 2026-27": { "format", "link" } }`), else create it and save the link. Tabs:

- **One per month**, named like `Jan '26`, `Feb '26` (three-letter month, apostrophe, two-digit year), in month order. The run's `YYYY-MM` maps to it (`2026-01` is `Jan '26`). Created by the first run for that month.
- **Accounts**: the whole chart of accounts from the accounting app, every type, not only expense accounts or the ones used this month. Columns: `Account` (full name, parent included), `Type`, `Id`. Refreshed on every run.

Columns of a month tab. The same columns in the same order on every tab and every workbook, with these exact headers: never reorder, rename, add or drop one. Invoice facts first (the good-to-have ones hidden), then what Claude worked out, then the person's decisions last. Read a tab back by header name, not position.

| Column | Content |
| --- | --- |
| File | The file name, linked to its source |
| Vendor, GSTIN, Bill number, Bill date, Subtotal, Tax, Total | From the extraction. Always shown |
| *Hidden:* Vendor PAN, Due date, Currency, CGST, SGST, IGST, Cess, Tax rate, Place of supply, Order number, Adjustment, Line items, Lowest confidence | The rest of the extraction, in this order. Filled for every row, but the columns are hidden so the sheet stays easy to scan. `Line items` is one cell, one line per item: `name, HSN/SAC, qty × rate = amount`. `Lowest confidence` is the smallest `confidence` of the row's fields |
| Review? | Claude's call: `Yes` when a person must look at the row (below), else blank |
| Why | Claude's reasons: every flag, and for an unsure account its ranked options with reasons. Else how the account was chosen (`rule`, `history`, `reading`) |
| GL account | Claude's pick, which the person can change. The whole column is a dropdown of the `Accounts` tab |
| Approve | Checkbox: one click to approve the row |
| Exclude | Checkbox: never push this row. Both unticked means not decided (held) |
| Result | Filled by `/push-to-crm`: `Draft bill <number>` linked to the bill, `Already in the app`, or the failure |

Hide the good-to-have columns with the format's own hide-column feature (not deleted, not zero width), so a person can unhide them. If the format can't hide columns, group them or put them last-but-before `Review?` as they are, and say so once.

**A row needs review** when its `status` is `flagged`, `duplicate` or `failed`, or its `gl` is unsure or null. Highlight the whole row (amber) and put `Yes` in `Review?`. Rows without it were extracted, verified and coded with confidence.

## Summary panel

To the right of each month tab's table, leave one empty column, then a small panel at the top of the sheet. Every figure is a formula over the table, so it updates as people tick boxes. No pasted numbers.

| KPI | Formula over |
| --- | --- |
| **Remaining for approval** | rows with neither Approve nor Exclude ticked |
| Of those, needing review | the same rows with `Review?` = `Yes` |
| Approved / Excluded | count of each tick |
| Invoices, total amount, total tax | the table's rows and its Total and Tax columns |
| Amount approved | Total where Approve is ticked |
| Duplicates, failed | rows whose `Why` says so |
| Top 3 vendors by amount | grouped Total by vendor |

Charts, only when the format can draw them (a chart that can't be drawn is skipped, never faked with text): a progress bar or donut of Approved, Excluded and Remaining, and a bar chart of Total by GL account. Build them from the panel's cells, not the raw rows. Where there are no charts, the KPI figures alone stay.

New rows go under the existing rows of the month tab, flagged rows first within a run's batch. Never overwrite a row a person has touched.

## Sync decisions

Do this at the start of `/run-invoice-extraction` and `/push-to-crm`, and whenever the user says they have reviewed. Read the month tab back and compare each row with its record in `results.json`:

- **Approve** ticked → `approved`; **Exclude** ticked → `excluded`; neither → no decision yet (`held` if the user says to hold it). If both are ticked, Exclude wins.
- A changed value (vendor, bill number, date, amounts) → `corrected`, with `changes: [{ field, from, to }]`, written into `extraction` too. Do the same for a changed **GL account**: look its `Id` up in the `Accounts` tab, set `gl.source` to `asked` and `sure: true`.
- An approval or a correction sets `reviewed: true`. Record `at` as the time of the sync.
- If the user says "approve everything that isn't highlighted", approve every undecided row without `Review?`, and tick their Approve boxes.

Tell the user in one line how many rows were approved, corrected, excluded, held and still undecided.

## Scheduled runs

A scheduled run never asks anything and never pushes. It extracts, fills the month tab and stops. If `review.notify` is set, it sends one email to that address through Composio, with the workbook link and the counts (new, needing review, duplicates, failed). The person opens the workbook whenever suits them, decides, and runs `/push-to-crm`.

## Inline table

When the format is `inline`, show one table, a row per new invoice, with the same columns (file linked to its source, vendor, GSTIN, bill number, bill date, subtotal, tax, total, GL account with how it was chosen, flags), flagged rows first, and put ⚠️ in front of rows that need review. Ask for a decision per row in chat: **approve**, **correct** a value, **exclude** or **hold**.
