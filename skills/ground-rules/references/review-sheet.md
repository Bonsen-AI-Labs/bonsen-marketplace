# Review sheet

One layout for every list a person decides on: gathered invoices, extracted bills, bank lines, reconciliation items, journals.

## Format

`review.format` in the settings, first that works: `sheet` (the host's native spreadsheet, in Claude a Sheets artifact), `app` (Google Sheets or Excel through Composio), `file` (`.xlsx`, a copy in `ENTITY/review/`), `inline` (a table in chat). If the saved format fails in a run with a person present, use the next one and say so once. An unattended run does not fall back.

## Workbook

One workbook per workflow and financial year, for example `Bills – FY 2026-27`. Its link is saved in `ENTITY/review.json` under the workflow and year. Tabs:

- **One tab per month**, named `Oct '26`, created by the first run for that month.
- **Missing**: documents a person must still get. Columns: Item, Amount, Date, Owner, Status, Your note.
- **Done**: rows moved here after they are written, with their Result.
- **Lists** the dropdowns use, for example `Accounts` (the full chart of accounts: Account, Type, Id), refreshed each run.

## Columns of a month tab

The workflow's fact columns first (its mode file names them; the first is the item, linked to its source), then always these, with these headers (a workflow that books nothing, such as gathering, leaves Proposed booking and Evidence empty):

| Column | Content |
| --- | --- |
| Group | `Ready` or `Needs review`. Ready rows are sure: rules, precedent and every check agree |
| Proposed booking | Account and tax, plus debit and credit lines for a new kind of entry |
| Evidence | The past entry or document this follows, linked |
| Why | For Needs review: each reason, one per line, with the field's confidence. For Ready: how it was decided (rule, precedent, reading) |
| Approval | Dropdown: Approve, Change, Hold, Personal, Exclude. Empty means not decided |
| Your note | The reviewer's words |
| Answer | The run's reply to Your note: what it changed, or why it did not |
| Result | Filled when written: the app's record, linked, or the failure |

Needs review rows come first and are shaded amber. Never reorder, rename or drop these columns. Read a tab back by header, not position. Never overwrite a row a person changed. After a write, read the tab back and check the row count.

## Sync

At the start of a run, and when the person says they are done, read the tab back:

- Approve: approved. Exclude or Personal: never written (Personal also marks the document as not the company's). Hold: wait. Change: apply the change the note or the edited cells give, then the row is approved.
- An edited value is a correction: save `from` and `to` in the record. An edited account must be in the `Accounts` list.
- A new note is an instruction: do what it asks when it is a change, a decision or a question you can answer, and write the outcome in Answer. A note never writes to an app by itself.
- Tell the person in one line how many rows were approved, changed, held, excluded and still open.
