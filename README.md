# Bonsen Finance plugin

Finance workflows for Claude, Codex and Devin, run through [Composio](https://composio.dev). No Bonsen account, no login, no web UI: just skills and subagents.

| Skill | Mode | What it does |
| --- | --- | --- |
| `setup` | | Checks Composio, asks where your invoices arrive and which storage and accounting apps you use, connects them through it, and saves the invoice folder, the company details and what the company is registered for. Also saves your company's own rules and methods, from a document, a screenshot or your answers. |
| `close-month` | `run` | The conductor. Shows every task of the month with its status, runs the open ones in order through the other skills, and brings you everything that needs your yes in one review. |
| | `adjust` | Month-end entries from your schedules: prepaid costs, depreciation, accruals and their reversals, unbilled and deferred revenue, foreign currency revaluation. |
| | `calendar` | What must be filed or paid and when, with what is overdue and due soon. |
| | `binder` `lock` `year-end` | The month's working papers in one place, the period lock, and the year-end list. |
| `ap-bills` | `gather` `scan` | Finds vendor invoices scattered across your email, chats and notes, checks each is really an invoice billed to your company, and files it by invoice date into the folder structure you already use. |
| | `extract` | Extracts and independently verifies a month's invoices, checks duplicates, picks a GL account for each, and puts them in a review spreadsheet. |
| | `post` | After your yes, creates draft bills in your accounting app with the PDF attached and the tax to withhold worked out by a script. |
| | `claims` `summary` | Employee expense claims and card spends. A month summary by email. |
| `ap-payments` | `plan` `advice` | The list of bills to pay: ranked by due date and by the legal limit for small suppliers, net of tax withheld, within the cash you have, with a payout file for your bank. Remittance advice after payment. |
| `ar-billing` | `invoice` | Builds a customer invoice from the work done and your own rates and rules, numbers it, and creates it in your accounting app or as a PDF. |
| | `collect` `receipts` | What customers owe by age, reminder drafts, and money received matched to invoices. |
| `payroll` | `run` `post` `payslips` | Works out each employee's pay by your method (unpaid leave, tax withheld, statutory deductions), shows the pay sheet, posts the journal, gives the bank payout list and the payslips. |
| `bank-and-recon` | `convert` | Converts a bank statement export into the CSV your accounting app imports, and checks every row against the bank's balances. Supports HDFC Bank so far; more banks can be added as readers. |
| | `code` `reconcile` | Codes bank and card lines by your rules, matching bill payments first. Proves each account's statement balance equals the books and sorts every open item. |
| `tax-compliance` | `tds` | Tax withheld for the month by code, checked against the books, with the deposit figures and the quarterly statement data. |
| | `gst-match` `gst-returns` | Input tax credit matched to the tax portal's data. The return figures: outward tax, credit set-off, cash to pay. |
| | `income-tax` | The year's income tax estimate and the next advance tax instalment. |
| `reporting-fpa` | `statements` | Profit and loss, balance sheet, cash flow and ratios from the trial balance, proved to balance. |
| | `flux` | What changed against last month and the budget, who drove it, and an explanation for each change that matters. |
| | `budget` `forecast` `cash` `pack` | Budget, profit and loss forecast with its assumptions, 13-week cash, and the monthly management report. |

Say what you want in plain words ("close November", "run payroll", "who owes us money"), or name the mode: `/ap-bills extract 2026-10`.

## How it works

- **A script does every calculation.** Pay, tax, totals, ages, depreciation and statements are worked out by tested Python scripts. The AI reads documents, asks questions, and explains. It never does arithmetic on your money.
- **Nothing is written without your yes.** Every write to your accounting app is first saved as a proposal, shown to you, and logged with your approval. A scheduled run stops there and waits.
- **Your method, not ours.** How you bill, pay, and work out salaries lives in a private company profile in your own folder. Give it once, as a document, a sheet or answers. The plugin holds no company's data.
- **Country rules are data.** Tax rates, thresholds and due dates are tables with a date and sources (`engine/packs/`). India is included. They come from secondary sources: confirm them once against the official notification, and override any value in your profile. For another country, the plugin asks for the tables when it first needs them.

## What a person still does

The plugin prepares; it does not act for you outside your books. You (or someone allowed to) still: pay from the bank, file returns and pay taxes on the government portals, sign financial statements and returns, and have the accounts audited when the law requires it. Tax positions that need judgement are shown to you as questions, never decided by the AI.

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

Invoices, results, your company's rules and the approval log stay in `.finance/<company>/` in your working folder, one folder per company or client. A folder from an older version is moved to this layout on the next run. Nothing is sent to Bonsen. Invoice contents pass through your AI tool and Composio, and only to the storage and accounting apps you connected. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan.

## For contributors

Edit `plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).

[workflows.json](workflows.json) declares entry skills, ordered mode references, typed inputs, app permissions, engine capability references and stable acceptance IDs with informational descriptions. Logical apps derive from `permissions[].app`. Its schema is [schemas/workflows.schema.json](schemas/workflows.schema.json); [the hosted contract](docs/workflow-contract.md) maps each extract ID to one required host check and explains conditional evidence. Hosted S2 enables only `ap-bills extract`, requiring `review.format = app`, verified preconnected access and an existing authorised Composio workbook without fallback. Workbook-wide dedup lookup is read-only; writes stay on authorised month/Accounts tabs. All other modes carry a disabled reason. The declaration grants no app access; host checks enforce permissions and completion. Existing interactive skills retain their behaviour.

Validation checks the schema, mode routing against the actual skills, file paths, script ownership and the extraction-only policy. The Node validator intentionally supports only the JSON Schema keywords used by this schema and rejects unsupported keywords. Run `python3 -m unittest discover -s tests -v` with `xlrd==2.0.1` and `jsonschema==4.23.0` installed for the offline script and workflow tests, including independent Draft 2020-12 schema checks. Workflow declarations and their schema participate in the normal plugin version-bump checks.

The synthetic hosted-extract fixture tests declaration/seed shape only. Startup, unsupported-format rejection and prior-tab reconstruction still need executable offline host acceptance tests in Agents S2, as listed in the hosted contract. This repo contains no shadow host runtime or live connector proof.

| Folder | Holds |
| --- | --- |
| `skills/` | One skill per workflow. Its steps are modes in `references/`. |
| `engine/` | Every calculation and parser, as scripts with no knowledge of the host or the apps. The build copies each into the skills that run it. |
| `engine/packs/` | Country tables: tax rates, thresholds, due dates. Data only, each with its date and sources. |
| `schemas/` | JSON Schemas of the work folder's files: settings, month status, proposals, approval log. |
| `agents/` | Optional subagents. |
| `tests/` | Script tests on made-up data. |
