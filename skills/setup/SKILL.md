---
name: setup
description: Set up this finance plugin for a company or client. Connects the user's invoice sources, storage and accounting apps through Composio, and saves the company details, the invoice folder and its layout, the review sheet and the people who review and approve. Use when the user asks to set up this plugin, add a company or client, save a company rule or method, or when another skill says to run /setup.
---

Follow the `ground-rules` skill. Setup writes only `ENTITY/settings.json` and `ENTITY/profile/`; it changes nothing in any app. Keep replies short and ask with your question tool when you have one. A value already saved is shown in one line, not asked again.

`STATE` is `python3 "SCRIPTS/finance_state.py"` (`SCRIPTS` is this skill's `scripts/` folder). Save the settings after each step, so nothing is asked twice:

```json
{
  "entity": { "id": "<kebab-case>", "name": "<as the user says it>" },
  "company": { "name": "", "country": "<ISO 2-letter>", "gstin": "<tax ID, or \"\" if none>", "currency": "<ISO 3-letter>", "fy_start": "<MM>", "entity_type": "<legal form, e.g. llp>", "registrations": ["<e.g. gst_monthly, tds, payroll, sales>"] },
  "sources": [{ "toolkit": "", "account": "<connected account id or alias>", "label": "<as the user knows it>", "scope": "<label, folder, channels>" }],
  "storage": { "toolkit": "", "folder": "<path or link>", "layout": "<how a month is found>", "example": "<a date and its path>", "download": "composio | graph | m365" },
  "accounting": { "toolkit": "", "workspace": { "id": "", "name": "" } },
  "review": { "format": "sheet | app | file | inline", "reviewer": "", "approver": "", "notify": "<email, optional>" },
  "summary": { "to": [""], "from": { "toolkit": "", "account": "" } },
  "gather": { "auto_upload": false },
  "tolerance": "<largest difference closed by an approved round-off, in the books' currency>"
}
```

## Steps

1. **Company.** Find the entity with `STATE entity --root .finance`. If `python3 "SCRIPTS/migrate_layout.py" scan` says `legacy: true`, move the older layout first (`migrate_layout.py migrate --dry-run`, show what moves, then run it). New company: ask its name, tax ID and country; the currency and financial-year start follow from the country unless the user says otherwise. Ask its legal form and which of these apply, saved as `registrations`: GST (monthly or quarterly filer), tax withheld (TDS), payroll, sales invoices, expense claims. They decide which close tasks and due dates apply.
2. **Apps.** Ask which storage app keeps their filed invoices and which accounting app they use (never assume one). Connect each through Composio. With several accounting workspaces, ask which. No accounting app yet: extraction still works; posting does not.
3. **Invoice sources.** Ask where vendor invoices reach them (mailboxes, chats, notes, a shared folder). List the connected accounts for each, ask which to watch and where in each, and prove each with one read of recent items. "None, I upload them myself" is a valid answer (`sources: []`).
4. **Folder.** Ask for the top folder of filed invoices. List it and enough sub-folders to see how a month is told apart, write that in two sentences, and confirm it with an example: "an invoice dated 14 Nov 2026 goes to `<path>`".
5. **Proof.** Download one PDF from the folder (save the method that worked as `storage.download`) and count the files of the latest month. Pick the review format (ground-rules' `references/review-sheet.md`) and say why in one line.
6. **People and rules.** Ask who reviews and who approves, who gets the month summary and from which mailbox, and the round-off tolerance. Ask once whether gathering may upload invoices into month folders (never overwrite or delete). Offer to bring in rules they already have (ground-rules' `references/work-folder.md`, "Company rules").

Then run `STATE settings --root .finance --id <entity>`. Anything in `missing` sends you back to its step. Report one line per step, done or what is open, and the next command: `/ap-bills gather`, then `/ap-bills extract <YYYY-MM>`.

A schedule (weekly gathering and extraction) is set by the host or the user's scheduler, with the entity id in the command. A scheduled run never writes to the accounting app.

## Fixes

| Failed | Fix |
| --- | --- |
| Folder not found or 403 | The link must open the folder itself, and the connected account needs access to it. |
| Accounting reads fail | Wrong workspace, or the user's role in the app has no access to bills, journals or reports. Change the role in the app, not the connection. |
| SharePoint download fails | Connect Microsoft Graph in Composio, or enable the Microsoft 365 connector. |
| A source has no Composio tool | Leave it out and say so. |
