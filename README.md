# Bonsen Finance plugin

Finance workflows for Claude, Codex and Devin, run through [Composio](https://composio.dev). No Bonsen account, no login, no web UI: just skills and subagents.

| Skill | Mode | What it does |
| --- | --- | --- |
| `ground-rules` | | The rules every skill follows: apps through Composio, your company's own rules, one review sheet, and nothing written to your books without your yes. |
| `setup` | | Checks Composio, asks where your invoices arrive and which storage and accounting apps you use, connects them through it, and saves the invoice folder and company details. Also saves your company's own rules and methods, from a document, a screenshot or your answers. |
| `ap-bills` | `gather` | Finds vendor invoices scattered across your email, chats and notes, in as many mailboxes and accounts as you connect, checks each is really an invoice billed to your company, and files it by invoice date into the folder structure you already use. Confident ones are uploaded after one yes; the rest wait in the review sheet. Give it a month or a period ("last 3 months"). |
| | `extract` | Downloads a month's vendor invoices, extracts and independently verifies each one, checks duplicates, picks a GL account for each (asking you when unsure), and puts them in a review spreadsheet. |
| | `post` | After you say yes, creates the approved bills in your accounting app (as drafts where the app allows), with the invoice PDF attached, and the vendors they need. Each write is saved as a proposal and logged with your approval first. |
| | `summary` | When a month is done, emails a short summary: each invoice with its file link and whether it is matched, then the suspense list. |
| | `claims` | Collects employee expense claims and card spends, checks each receipt and duplicates, and posts the approved ones. |
| | `pay` | Lists which bills to pay within the cash available (small-supplier limits first), makes the payout file for your bank after your yes, and drafts remittance advice. |
| `bank-and-recon` | `convert` | Converts a bank statement export into the CSV your accounting app imports. A Python script does it and checks every row against the bank's balances before writing, so no AI retypes your numbers. Supports HDFC Bank so far; more banks can be added as readers. |
| | `code` | Codes bank and card lines by your rules and past entries, matching bill payments first, and posts the approved lines. |
| | `reconcile` | Proves each bank and card account's statement balance equals the books, sorts every open item by type, cause and age, and flags what blocks the month close. Also payables, receivables and between your own entities. |
| `ar-billing` | `invoice` | Builds customer invoices from the work done and your rates, numbers them, and creates them in your accounting app or as a PDF. |
| | `collect` | Shows what customers owe by age and drafts reminders. |
| | `receipts` | Matches money received to invoices and books it, including foreign-currency receipts through a payment platform with its fee. |
| `payroll` | `run` | Works out each month's pay by your own method (leave, tax withheld, statutory deductions, claims) and shows the pay sheet for your yes. |
| | `post` | Posts the payroll journal, saves the month, and gives the payout list. |
| | `payslips` | Makes payslips from the payroll that was posted. |
| `close-month` | `run` | Shows every task of the month and what blocks what, runs the open ones, and asks for all approvals at once. Also the calendar of filing and payment dates, and year-end. |
| | `adjust` | Recurring journals (such as salaries booked by journal), depreciation, prepaid costs, accruals, unbilled and deferred revenue, currency. |
| | `taxes` | Tax withheld and its deposit, GST match and return, advance tax: figures to pay and file. |
| | `lock` | Locks the month once it is complete, with an index of its working papers; reopens only on your word. |
| `reporting` | `statements` | Profit and loss, balance sheet, cash flow and ratios that tie to your books, and what changed and why. |
| | `plan` | Budget, forecast, 13-week cash and runway, and the monthly management pack. |

Say what you want in plain words ("gather my invoices", "reconcile the October bank account"), or name the mode: `/ap-bills extract 2026-10`.

## You need

**Composio**, connected in your AI tool (in Claude: Settings → Connectors). It manages access to your storage, accounting and spreadsheet apps. Setup connects the apps you use through it.

## Install

**Claude** (Claude Code, claude.ai and the desktop app):

```
/plugin marketplace add Bonsen-AI-Labs/bonsen-marketplace
/plugin install bonsen-finance@bonsen
```

**Codex:** `codex plugin marketplace add Bonsen-AI-Labs/bonsen-marketplace`, then install `bonsen-finance`.

**Devin:** `devin plugins install Bonsen-AI-Labs/bonsen-marketplace`.

Then say "set up Bonsen Finance".

## Where your data goes

Invoices, results, your company's rules and the approval log stay in `.finance/<company>/` in your working folder, one folder per company or client. Setup moves a folder from an older version to this layout. Nothing is sent to Bonsen. Invoice contents pass through your AI tool and Composio, and only to the storage and accounting apps you connected. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan.

## For contributors

Edit `plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).

Run `python3 -m unittest discover -s tests -v` with `xlrd==2.0.1` and `jsonschema==4.23.0` installed. Validation also checks the size of every skill file (see AGENTS.md).

| Folder | Holds |
| --- | --- |
| `skills/` | One skill per workflow. Its steps are modes in `references/`. |
| `engine/` | Every calculation and parser, as scripts with no knowledge of the host or the apps. The build copies each into the skills that run it. |
| `schemas/` | JSON Schemas of the work folder's files: settings, month status, proposals, approval log. |
| `agents/` | Optional subagents. |
| `tests/` | Script tests on made-up data. |
