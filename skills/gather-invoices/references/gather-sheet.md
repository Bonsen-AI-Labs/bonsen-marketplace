# Gathering sheet

Where the user sees what was gathered and approves what is left. One workbook per financial year, one page, no tabs per month. Use the same format as the review sheet: `review.format` in the settings (see `invoice-sop`'s `references/review-sheet.md`, "Formats"), and the same dropdowns, checkboxes, highlighting and hidden columns wherever the format supports them. If it supports neither colours nor checkboxes, the `Review?` and `Why` columns carry the same information.

## The workbook

Title `Bonsen Gathered Invoices – FY 2026-27` (the financial year, April to March, of the invoice date). Find it by the saved link in `.bonsen/gather.json` (`{ "FY 2026-27": { "format", "link" } }`), else create it and save the link. A different financial year is a different workbook. Ask once, at setup, that runs may create and update it and nothing else.

One page named `Invoices`. The same columns in the same order and the exact headers below: never reorder, rename, add or drop one. Read it back by header name.

| Column | Content |
| --- | --- |
| Month | The invoice's month, like `Nov '26` |
| Invoice date | `YYYY-MM-DD`, as a real date |
| Vendor, Invoice number, Total, Currency | From the reading. Blank when not read |
| File | The file name, linked to the file in storage once uploaded, else to the source message |
| Source | The app, the account's `label` and where it came from (`Gmail (ap@acme.com): vendor@x.com`, `Slack (Acme): #finance`), linked to the message. A file found in several accounts lists each, separated by `; ` |
| Received | The date it arrived |
| Folder | The destination folder it goes to or went to |
| Review? | `Yes` when a person must look (below), else blank |
| Why | Every reason in the record's `why`. Else `confident` |
| Approve | Checkbox: upload this row |
| Exclude | Checkbox: never upload this row. Both unticked means not decided |
| Result | `Uploaded`, `Already in storage`, `Excluded`, or the failure reason |

Hidden but filled: `Vendor GSTIN`, `Kind`, `Lowest confidence`, `Id` (the record's `id`, used to match rows). Put them after `Result`.

## Order and colour

- **Sorted by invoice date**, oldest first, then vendor. Rows with no readable date go last, under their received date. After adding rows, re-sort the whole table; a row keeps its ticks and values when it moves.
- **Colour by month.** Fill each row (every column up to `Why`) with its month's soft colour, so a month reads as a band. Twelve fixed light colours, one per calendar month, the same in every workbook and year (January light blue, February light green, March light yellow, April light peach, May light pink, June light lilac, July light teal, August light orange, September light mint, October light rose, November light sky, December light sand). Apply them with the format's conditional formatting on `Month` where it has it, so rows keep their colour after sorting or editing.
- **Review rows stand out.** A row that needs review (`Review?` = `Yes`) keeps its month fill but gets a strong amber fill on `Review?`, `Why`, `Approve` and `Exclude`, with `Review?` in bold. Rows without it are confident.
- Freeze the header row and the first two columns.

## When a row needs review

When its record is `review` (see `gather-invoices`, step 7), or it failed to upload. A duplicate is `Review?` = `Yes` and `Result` = `Already in storage` (or the record it matches in `Why`), and is never uploaded unless the user ticks Approve.

## Summary line

Above the header, one frozen row of formulas over the table (no pasted numbers): `Invoices`, `Uploaded`, `Need your yes` (Review = Yes with neither tick), `Excluded`.

## Sync decisions

At the start of every `/gather-invoices` run, and when the user says they have reviewed or says "go", read the sheet back and compare each row (matched by `Id`) with its record:

- **Approve** ticked → `approved`; **Exclude** ticked → `excluded`; neither → undecided. Both ticked: Exclude wins.
- A changed `Invoice date`, `Vendor`, `Invoice number` or `Folder` is a correction: write it into the record's reading and `destination`, and record `changes: [{ field, from, to }]`. A changed date recomputes the folder unless the user typed a folder.
- Record `at` as the time of the sync.

Tell the user in one line how many rows were approved, corrected, excluded and are still undecided.

## Inline table

When the format is `inline`: one table, a row per record, sorted by invoice date, the same columns without the hidden ones, ⚠️ in front of rows that need review. Ask per row: **approve**, **correct** a value, **exclude** or **hold**.
