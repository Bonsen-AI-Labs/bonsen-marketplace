# Bonsen Finance plugin

Finance workflows for Claude, Codex and Devin, run through [Composio](https://composio.dev). No Bonsen account, no login, no web UI: just skills and subagents.

| Skill | Mode | What it does |
| --- | --- | --- |
| `setup` | | Checks Composio, asks where your invoices arrive and which storage and accounting apps you use, connects them through it, and saves the invoice folder and company details. Also saves your company's own rules and methods, from a document, a screenshot or your answers. |
| `ap-bills` | `gather` | Finds vendor invoices scattered across your email, chats and notes, in as many mailboxes and accounts as you connect, checks each is really an invoice billed to your company, and files it by invoice date into the folder structure you already use. Confident ones are uploaded straight away; the rest wait in a one-page sheet until you say go. |
| | `scan` | A manual gather over a period you choose (a month, a range, "last 3 months"). |
| | `extract` | Downloads a month's vendor invoices, extracts and independently verifies each one, checks duplicates, picks a GL account for each (asking you when unsure), and puts them in a review spreadsheet. |
| | `post` | After you say yes, creates draft bills in your accounting app, with the invoice PDF attached, and the vendors they need. Each write is saved as a proposal and logged with your approval first. |
| | `summary` | When a month is done, emails a short summary: each invoice with its file link and whether it is matched, then the suspense list. |
| `bank-and-recon` | `convert` | Converts a bank statement export into the CSV your accounting app imports. A Python script does it and checks every row against the bank's balances before writing, so no AI retypes your numbers. Supports HDFC Bank so far; more banks can be added as readers. |
| | `code` | Codes bank and card lines by your rules in a sheet, matching bill payments first, then builds one journal import file. |
| | `reconcile` | Proves each bank and card account's statement balance equals the books, sorts every open item by type, cause and age, and flags what blocks the month close. Also payables, receivables and between your own entities. |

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

Invoices, results, your company's rules and the approval log stay in `.finance/<company>/` in your working folder, one folder per company or client. A folder from an older version is moved to this layout on the next run. Nothing is sent to Bonsen. Invoice contents pass through your AI tool and Composio, and only to the storage and accounting apps you connected. To keep them out of model training in Claude, turn off "Help improve Claude" in Settings → Privacy, or use a Team or Enterprise plan.

## For contributors

Edit `plugin.src.json`, never the generated manifests. Run `node scripts/build-manifests.mjs`, then `node scripts/validate.mjs`. See [AGENTS.md](AGENTS.md).

[workflows.json](workflows.json) declares entry skills, ordered mode references, typed inputs, app permissions, engine capability references and stable acceptance IDs with informational descriptions. Logical apps derive from `permissions[].app`. Its schema is [schemas/workflows.schema.json](schemas/workflows.schema.json); [the hosted contract](docs/workflow-contract.md) maps each setup/extract ID to one required host check and explains conditional evidence. Hosted v0.1.2 enables interactive `setup` with settings reuse, read-only discovery/access proofs and host-owned exact resource approval. Launch accepts only `--entity`; remaining answers are collected interactively. Agent setup writes are confined to its company settings file, while only the host persists exact bindings after typed terminal yes. Stable result reasons distinguish answer/connection waits from incomplete evidence. `ap-bills extract` remains enabled, requiring `review.format = app`, verified preconnected access and an existing authorised Composio workbook without fallback. Workbook-wide dedup lookup is read-only; writes stay on authorised month/Accounts tabs. All other modes carry a disabled reason. The declaration grants no app access; host checks enforce permissions and completion. Existing interactive skills retain their behaviour.

Validation checks the schema, mode routing against the actual skills, file paths, script ownership and the setup/extract permission ceilings. The Node validator intentionally supports only the JSON Schema keywords used by this schema and rejects unsupported keywords. Run `python3 -m unittest discover -s tests -v` with `xlrd==2.0.1` and `jsonschema==4.23.0` installed for the offline script and workflow tests, including independent Draft 2020-12 schema checks. Workflow declarations and their schema participate in the normal plugin version-bump checks.

The synthetic hosted-extract fixture tests declaration/seed shape only. Startup, unsupported-format rejection and prior-tab reconstruction still need executable offline host acceptance tests in Agents S2, as listed in the hosted contract. This repo contains no shadow host runtime or live connector proof.

| Folder | Holds |
| --- | --- |
| `skills/` | One skill per workflow. Its steps are modes in `references/`. |
| `engine/` | Every calculation and parser, as scripts with no knowledge of the host or the apps. The build copies each into the skills that run it. |
| `schemas/` | JSON Schemas of the work folder's files: settings, month status, proposals, approval log. |
| `agents/` | Optional subagents. |
| `tests/` | Script tests on made-up data. |
