# Review sheet

Where the user reviews invoices instead of reading a table in chat. One workbook per financial year, one tab per month, so scheduled runs and later visits all land in the same place.

## Formats

`review.format` in the settings. `/setup` saves the first of these that the tool can do. A hosted run uses only `app` (see "Hosted run" below):

1. **`sheet`**: the host's own native spreadsheet artifact, made and shown in the conversation. Check the host's artifact or output types for a spreadsheet type (in Claude, a Sheets artifact). Prefer it to a file.
2. **`app`**: a spreadsheet in an app connected through Composio (Google Sheets, Excel). Made and edited as the `composio` skill says.
3. **`file`**: an `.xlsx` file the tool makes and shows (CSV only when it cannot make `.xlsx`). Keep a copy in `ENTITY/review/`.
4. **`inline`**: the table in chat, as in "Inline table" below. Nothing else changes.

Settings with `sheet` from an older setup, on a host with no native spreadsheet artifact, mean `file`. In a local run, if the saved format fails, use the next one that works and say so once. A hosted run never falls back.

This order is for every table a skill gives a person to review or decide on, not only invoices: reconciliation open items, booking proposals, issue lists and GL coding.

Use dropdowns and row highlighting wherever the format supports them. If it supports neither, the `Review?` and `Why` columns still carry the same information.

## The workbook

Title `Invoices – FY 2026-27` (the financial year, April to March, that the month falls in). Find it in the saved link in `ENTITY/review.json` (`{ "FY 2026-27": { "format", "link" } }`), else create it and save the link. Tabs:

- **One per month**, named like `Jan '26`, `Feb '26` (three-letter month, apostrophe, two-digit year), in month order. The run's `YYYY-MM` maps to it (`2026-01` is `Jan '26`). Created by the first run for that month.
- **Accounts**: the whole chart of accounts from the accounting app, every type, not only expense accounts or the ones used this month. Columns: `Account` (full name, parent included), `Type`, `Id`. Refreshed on every run.

Columns of a month tab. The same columns in the same order on every tab and every workbook, with these exact headers: never reorder, rename, add or drop one on your own. Invoice facts first (the good-to-have ones hidden), then what Claude worked out, then the person's decisions last. Read a tab back by header name, not position.

| Column | Content |
| --- | --- |
| File | The file name, linked to its source |
| Vendor, GSTIN, Bill number, Bill date, Subtotal, Tax, Total | From the extraction. Always shown |
| *Hidden:* Vendor PAN, Due date, Currency, CGST, SGST, IGST, Cess, Tax rate, Place of supply, Order number, Adjustment, Line items, Lowest confidence | The rest of the extraction, in this order. Filled for every row, but the columns are hidden so the sheet stays easy to scan. `Line items` is one cell, one line per item: `name, HSN/SAC, qty × rate = amount`. `Lowest confidence` is the smallest `confidence` of the row's fields, formatted as a percentage |
| Review? | Claude's call: `Yes` when a person must look at the row (below), else blank |
| Why | Claude's reasons. The first line is always `Confidence NN%` (the row's lowest field confidence, `confidence` × 100, rounded). It can be below 90% on a row with no flag, because only the critical fields and `vendor_name` get a low-confidence flag. That is expected. When a sync handled a comment on this row, the second line is `Comment: <outcome>`. When a flag concerns a field, give its own percentage, e.g. `Total 62%`. Then every flag, and for an unsure account a new line `GL unsure:` followed by one line per option, each `• <Account> – <few words> (NN%)` with its confidence. Only highly probable options; just the chosen account when none else is. No "no rule, too little history" boilerplate. Use line breaks inside the cell, one flag or option per line. Else how the account was chosen (`rule`, `history`, `reading`) |
| GL account | Claude's pick, which the person can change. The whole column is a dropdown of the `Accounts` tab |
| Approve | Checkbox: one click to approve the row |
| Exclude | Checkbox: never push this row. Both unticked means not decided (held) |
| Comments | The reviewer's free text, for example `Bill date should be Feb 2026, not Jan` or `GL should be Software subscriptions`. Claude reads and acts on it at the next sync (see "Sync decisions") |
| Approved by | Filled by `/ap-bills post` when it pushes the row: `Auto` for a confident row pushed without a person approving it, `Person` for one the person approved or corrected. Blank until pushed or when excluded |
| Result | Filled by `/ap-bills post`: `Draft bill <number>` linked to the bill, `Already in the app`, or the failure |

Hide the good-to-have columns with the format's own hide-column feature (not deleted, not zero width), so a person can unhide them. If the format can't hide columns, group them or put them last-but-before `Review?` as they are, and say so once.

**A row needs review** when its `status` is `flagged` (a foreign-currency invoice always is), `duplicate` or `failed`, or its `gl` is unsure or null. This matches the table in step 8 of `REFS/extract.md`. An unsure `gl` is not a flag and does not change `status`, and a missing Rulebook does not by itself make `gl` unsure. Highlight the whole row (amber) and put `Yes` in `Review?`. A duplicate dropped in step 5 of `REFS/extract.md` has no row. A duplicate found in step 7 has one. Rows without it were extracted, verified and coded with confidence: a clean invoice has `flags: []`, `status: extracted` and a sure `gl`.

## Writing the sheet

Do these in order on every run that writes to the workbook:

1. List the workbook's tabs.
2. Read the headers and the used range of the month tab and of the `Accounts` tab before any write. Find each column by its header.
3. Create the month tab or the `Accounts` tab only when step 1 did not list it, with the headers above.
4. Write the whole chart of accounts to `Accounts`, every account.
5. Write every new month row, under the rows already there. Never overwrite a row a person changed.
6. Add the GL account dropdown, the checkboxes, the hidden columns and the highlights, as far as the format allows.
7. Read the month tab back. Check that its row count is the old count plus the new rows. If it is not, say so in the report.

## Hosted run

> - The review format is `app`. Never use another format.
> - The `File` cell is the plain file name. Never write a formula, so never a `HYPERLINK`. The link stays in `results.json`.
> - Skip the summary panel, the charts, merged cells, hidden columns and row highlighting when the bound tools cannot do them. Say so in one line in the report. `Review?` and `Why` still carry the same information.

## Summary panel

To the right of each month tab's table, leave one empty column, then the panel at the top of the sheet. Every figure is a formula over the table, so it updates as people tick boxes. No pasted numbers.

Layout: a merged title cell `Summary` across the panel's two columns, then one row per KPI with the label in the first column and its value in the second. Put a thin border around the whole panel and under each row, bold the labels and right-align the values, so every value is clearly next to its label.

| KPI | Formula over |
| --- | --- |
| **Remaining for approval** | rows with neither Approve nor Exclude ticked |
| Of those, needing review | the same rows with `Review?` = `Yes` |
| Approved / Excluded | count of each tick |
| **Auto-approved and pushed** | rows whose `Approved by` is `Auto` |
| Approved by a person and pushed | rows whose `Approved by` is `Person` |
| Invoices, total amount, total tax | the table's rows and its Total and Tax columns |
| Amount approved | Total where Approve is ticked |
| Duplicates, failed | rows whose `Why` says so |
| Top 3 vendors by amount | grouped Total by vendor |

Put two small helper tables under the KPIs, as formulas: Approved, Excluded and Remaining with their counts, and Total by GL account (the accounts used this month). Always draw these two charts from the helper cells, next to the panel, never skip them quietly:

1. **Donut** of Approved, Excluded and Remaining.
2. **Bar chart** of Total by GL account.

Use the format's real chart feature: for an `.xlsx`, native Excel charts (for example `openpyxl.chart` `DoughnutChart` and `BarChart`, anchored beside the panel); for Google Sheets or a native spreadsheet artifact, its chart or embedded-chart call. Open the result and check the charts appear. If the format truly can't draw charts, say so in one line and keep the KPI figures. Never fake a chart with text.

New rows go under the existing rows of the month tab, flagged rows first within a run's batch. Never overwrite a row a person has touched.

## Sync decisions

Do this at the start of `/ap-bills extract` and `/ap-bills post`, and whenever the user says they have reviewed. Read the month tab back and compare each row with its record in `results.json`:

- **Approve** ticked → `approved`; **Exclude** ticked → `excluded`; neither → no decision yet (`held` if the user says to hold it). If both are ticked, Exclude wins.
- A changed value (vendor, bill number, date, amounts) → `corrected`, with `changes: [{ field, from, to }]`, written into `extraction` too. Do the same for a changed **GL account**: look its `Id` up in the `Accounts` tab, set `gl.source` to `asked` and `sure: true`.
- An approval or a correction sets `reviewed: true`. Record `at` as the time of the sync.
- **Comments.** A row's `Comments` cell is an instruction from the reviewer. It is new when its text differs from `comment.text` in the record (empty at first). For each new one, do what it says, using the same fields and rules as above:
  - A value to change (a month or date, vendor, amount, bill number) or a GL account: apply it exactly as a correction, `changes` and `gl` included, and write the new value into the table cell too. A GL account must exist in the `Accounts` tab; else it is not done.
  - A local amount for a foreign-currency row (`INR 2,172.65`, with or without the bank line): save it in `local` with `source: "person"` and the `rate` worked out, as "Foreign currency" in `REFS/extract.md` says. It is not a correction of the invoice's values.
  - "Exclude", "hold" or "approve": record that decision. An approval from a comment also ticks the box.
  - Anything unclear, impossible or beyond these (for example "ask the vendor", "push this now"): change nothing, and say what is needed. A comment never pushes anything; pushing still needs the user's yes in `/ap-bills post`.
  - Save `comment: { "text", "outcome": "done: <what changed>" | "not done: <why>", "at" }` in the record, and put `Comment: <outcome>` on the second line of the row's `Why`, under `Confidence NN%`, so the reviewer sees what happened. Leave their comment text in the cell. If the comment gives a month other than the tab's, the row stays here and `Why` says so.
- If the user says "approve everything that isn't highlighted", approve every undecided row without `Review?`, and tick their Approve boxes.

Tell the user in one line how many rows were approved, corrected, excluded, held and still undecided, and how many comments were acted on or not done.

## Scheduled runs

A scheduled run never asks anything and never pushes. It extracts, fills the month tab and stops. If `review.notify` is set, it sends one email to that address through Composio, with the workbook link and the counts (new, needing review, duplicates, failed). After a month ends, it also runs the summary mode (`REFS/summary.md`) once for that month. The person opens the workbook whenever suits them, decides, and runs `/ap-bills post`.

## Inline table

When the format is `inline`, show one table, a row per new invoice, with the same columns (file linked to its source, vendor, GSTIN, bill number, bill date, subtotal, tax, total, GL account with how it was chosen, flags), flagged rows first, and put ⚠️ in front of rows that need review. Ask for a decision per row in chat: **approve**, **correct** a value, **exclude** or **hold**.
