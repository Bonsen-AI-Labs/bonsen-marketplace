# Bonsen Finance plugin

Finance workflows for Claude, Codex and Devin, run through [Composio](https://composio.dev). No Bonsen account, no login, no web UI: just skills and subagents.

| Skill | What it does |
| --- | --- |
| `setup` | Checks Composio, asks where your invoices arrive and which storage and accounting apps you use, connects them through it, and saves the invoice folder and company details. |
| `gather-invoices` | Finds vendor invoices scattered across your email, chats and notes, in as many mailboxes and accounts as you connect (Gmail, Outlook, Slack, Teams, Notion, group chats and more), checks each is really an invoice billed to your company, and files it by invoice date into the folder structure you already use. Confident ones are uploaded straight away; the rest wait in a one-page sheet (sorted by date, colour-coded by month, review rows highlighted) until you say go. |
| `scan-invoices` | A manual `gather-invoices` over a period you choose (a month, a range, "last 3 months"). It asks for the period when you don't give one. |
| `run-invoice-extraction` | Downloads a month's vendor invoices, extracts and independently verifies each one, checks duplicates, picks a GL account for each (asking you when unsure, with ranked options), and puts them in a review spreadsheet (one workbook a year, a tab a month, a GL account dropdown, rows that need you highlighted). |
| `push-to-crm` | After you say yes, creates draft bills, with the invoice PDF attached, for the confident invoices after one yes, and for the rest once you approve them, in your accounting app, and the vendors they need, and links each bill. |
| `month-summary` | When a month is done, emails a short summary: each invoice with its file link and whether it is matched, then the suspense list. |
| `convert-bank-statement` | Converts a bank statement export into the CSV your accounting app imports (Zoho Books, or a plain CSV any app can map). A Python script does it and checks every row against the bank's balances before writing, so no AI retypes your numbers. Supports HDFC Bank so far; more banks can be added as readers. |
| `gl-coding` | Codes bank and card lines by your rules in a Google Sheet, matching bill payments first, then builds one journal import file. |
| `bank-reconciliation` | Proves each bank and card account's statement balance equals the books, sorts every open item by type, cause and age, and flags what blocks the month close. Also payables, receivables and between your own entities. |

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

Invoices and results stay in `.finance/` in your working folder. Nothing is sent to Bonsen. Invoice contents pass through your AI tool and Composio, and only to the storage and accounting apps you connected. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan.

## For contributors

Edit `plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).
