# Workflow profile

The workflow profile records how this person or team handles invoices: where they come from, where results go, and how the team works. Nothing is assumed. Every run reuses the saved profile without asking again, and `/setup` is the only place it changes.

Format: a small JSON file validated by [the schema](workflow-profile.schema.json). Validate before saving with `node "<invoice-sop directory>/scripts/workflow-profile.mjs" validate <profile.json>` when Node is available, and fix anything it reports. Without Node, check the file against the schema by eye.

## What it holds

- `sources`: where invoices come from. One or more of `upload` (uploaded or attached PDFs), `google_drive`, `gmail`, `outlook`, `sharepoint_onedrive`, `notion`, `dropbox`, `box`, `other` (with a `label`). `location` names the folder, label, search or page, when there is one.
- `outputs`: where results go. One or more of `csv_excel` (CSV or Excel download), `zoho_books`, `xero`, `quickbooks` (bills and vendors files the person imports; nothing is pushed), `other` (with a `label`).
- `workflow`: `reviewer`, `approver`, `frequency` (`ad_hoc`, `daily`, `weekly`, `biweekly`, `monthly`, `other`), `organisation` (`month_folder`, `vendor_folder`, `flat`, `label_or_query`, `other`) and free `notes`.
- `mode` (optional): `local`, `connected` or `connected-v2`. Absent means ask, local first. `connected` and `connected-v2` need a `sharepoint_onedrive` source, because Connected Bonsen mode supports SharePoint only today.
- `format` is `bonsen.finance.profile/v1` and `updated` is the date it was saved.

## Where it is saved

Choose the storage the host can keep reliably, say where it went, and never save without the person's yes.

- **Hosts with file access** (command-line and desktop coding agents): a file named `finance-profile.json` in a `.bonsen` folder of the project or folder the person chooses. Ask which folder before the first save. Look for it there at the start of every run.
- **Chat apps without file access:** do not rely on the host's memory. Show the profile JSON, ask the person to keep it (in a project file, custom instructions or a note) and to paste or attach it at the start of a new chat. If the host has a project or files area the person points to, use it.
- Keep no profile in memory beyond the conversation unless the person asked. The profile holds names and locations, never passwords, tokens or invoice contents.

## Every run

1. Find the profile. If there is none and someone can answer, run the three setup questions from the `setup` skill, then save the answers here. If no one can answer (a scheduled or unattended run), do not ask: the unattended rule in [the mode choice](mode.md) applies.
2. Show a short summary before starting: sources, outputs, who reviews and approves, frequency and organisation. Do not ask again. Say that `/setup` changes it.
3. Read invoices from the profile's `sources` using the AI host's own connectors, and prepare the outputs it lists. A profile choice is a preference, not a permission: still never write to an accounting system.
