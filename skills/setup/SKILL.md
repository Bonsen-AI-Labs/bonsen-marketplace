---
name: setup
description: Set up this finance plugin for a company or client. Checks Composio, connects the user's invoice sources (email, chats, notes), storage and accounting apps through it, and saves the invoice folder, its layout, the company details and the company's own rules. Use when the user asks to set up this plugin, add a company or client, save a company rule or method, or when another skill says to run /setup.
---

## Hosted setup boundary

When the host selects `setup.setup`, launch accepts only its trusted `--entity`. Use that single company folder, read its saved settings and collect missing answers interactively. Never discover entities, list siblings, scan legacy state or migrate. The host alone invokes the read-only `settings` check in a company-scoped view with fixed root and entity; agents receive no raw script/shell capability or root/entity arguments. These restrictions replace the discovery and script-invocation instructions below for hosted runs.

Only this company's `settings.json` is agent-writable. External bindings are never settings authority and neither agents nor engine scripts may persist them. The host presents exact candidate connected-account/resource IDs, receives the person's typed terminal `yes`, then persists exactly that set outside agent-writeable files. Missing, declined or stale confirmation writes nothing; changed IDs require fresh confirmation. Verify active accounts in the shared consumer MCP connector account without claiming per-organisation user identity. A missing or expired connection stops setup with instructions to connect it outside the run; never manage connections or fall back to another connector. Later extract writes need a separate host grant.

Hosted setup permits only scoped discovery and access-proof reads. Keep proof PDFs in host transient memory, open without extraction and run the dry-run count through trusted code. Require an existing review spreadsheet with `review.format = app`. No remote writes, accounting writes, upload consent, scheduling or profile changes. Follow the pinned checklist within this boundary and report unavailable optional actions. Emit `status` and the stable reason declared in `workflows.json`: `waiting_for_user`, `waiting_for_connection` and `incomplete_evidence` all use `in_progress` but remain distinguishable; exact binding consent uses `pending_approval` with `binding_confirmation_required`.

Follow the `composio` skill for every app call. Keep replies short. Ask with your question tool when you have one, else a short numbered list. Never write to the accounting app, storage or any app here, except saving the settings file.

Each company or client is one **entity** with its own folder, `ENTITY` = `.finance/<entity>/` in the user's working folder. The folder layout, how to find the entity, and how an older layout is moved are in `REFS/state.md` (`REFS` is the absolute path of this skill's `references/` directory): read it first. The company's own rules and methods live in `ENTITY/profile/`, as `REFS/profile.md` says.

Settings live in `ENTITY/settings.json`. If you can't write files, show the JSON and ask the user to keep it and paste it at the start of the next chat.

```json
{
  "entity": { "id": "<folder name, kebab-case>", "name": "<name as the user says it>" },
  "sources": [{ "toolkit": "<email, chat or notes app>", "account": "<connected account id or alias>", "label": "<the address or workspace, as the user knows it>", "scope": "<label, search, channels or chats>" }],
  "storage": { "toolkit": "<storage app>", "folder": "<path or link>", "layout": "<note>", "example": "<a date and the path it goes to>", "download": "composio | graph | m365" },
  "gather": { "auto_upload": false },
  "accounting": { "toolkit": "<accounting app>", "workspace": { "id": "<id>", "name": "<name>" }, "bill_url": "<link pattern, optional>" },
  "review": { "format": "sheet | app | file | inline", "where": "<tool or app name>", "notify": "<email, optional>" },
  "summary": { "to": ["<email>"], "from": { "toolkit": "<email app>", "account": "<connected account id or alias>" } },
  "company": { "name": "<name>", "gstin": "<tax ID, or \"\" when the user says the company has none>", "currency": "<ISO code of the books, e.g. INR>" }
}
```

## Checklist

Setup is not done until every step below is done. Before step 1, show this checklist (with your task-list tool if you have one, else as a list in chat) and tick each line as its step finishes:

- [ ] 1 Composio connected
- [ ] 2 Storage and accounting apps chosen and connected
- [ ] 3 Invoice sources chosen, each account connected and read
- [ ] 4 Accounting workspace
- [ ] 5 Bill link
- [ ] 6 Review sheet format
- [ ] 7 Company name, tax ID and currency
- [ ] 8 Invoice folder
- [ ] 9 Folder layout and example confirmed
- [ ] 10 Settings saved
- [ ] 11 PDF download proven
- [ ] 12 Dry run
- [ ] 13 Report

Rules:

- Always walk every step in order, even when `ENTITY/settings.json` already exists. A value already in the settings is not asked again: show it in one line ("Company: Acme Pvt Ltd, 29ABCDE1234F1Z5") and move on unless the user says it's wrong. Only a missing value is asked. A step is skipped only by the user's own answer ("none", "no accounting software", "no PDFs yet"), and that answer is recorded in the settings (`sources: []`, and so on) so a later run can tell it was asked.
- Step 3 is never skipped for lack of an answer: ask it, even if the user only came for extraction.
- Before step 13, run `python3 "SCRIPTS/finance_state.py" settings --root .finance --id <entity>` (`SCRIPTS` is this skill's `scripts/` directory). It checks `sources` (a list, empty only if the user said none), `storage` with `folder`, `layout` and `example`, `gather`, `review`, and each of `company.name`, `company.gstin` and `company.currency`. Anything in `missing` sends you back to its step. `accounting` must be there too unless the user has none.

## Steps

0. **Entity** (before the checklist, as `REFS/state.md` says). One entity exists and the user named no other: use it. An older layout is found: move it with the script, then use it. Several exist: ask which, or whether to add a new one. None, or a new one: ask one question, the company's name, make its id from the name (lower case, words joined by `-`), and save `entity` and `company.name` to `ENTITY/settings.json`. Step 7 still asks for the tax ID and sets the currency.
1. **Composio.** Check the meta tools as the `composio` skill says. If missing, stop with its message.
2. **Ask which apps.** Never assume. Ask two questions, with these examples and "another". First: "Which app do you keep your invoices in, once filed?" (SharePoint, OneDrive, Google Drive, Dropbox, Box). Keep it that short: where they arrive is asked next. Second: "Which accounting software do you use?" (Zoho Books, QuickBooks, Xero, Tally). Search `COMPOSIO_SEARCH_TOOLS` for each answer and read its connection status. Connect any that are not active, as the `composio` skill says, and save the toolkit names Composio returns. If the user has no accounting software yet, extraction still works: skip the accounting steps and say `/ap-bills post` needs one.
3. **Invoice sources.** Invoices reach people in many places. Ask, as a multiple choice and with "another": "Where do vendor invoices reach you?" (Gmail, Outlook, Slack, Microsoft Teams, Notion, WhatsApp or Telegram group chats, Google Drive or a shared inbox folder, another). For each answer search `COMPOSIO_SEARCH_TOOLS` and list the accounts Composio has connected for it (several is normal: a personal and a shared mailbox, two workspaces). Show them by address or workspace name and ask which to monitor, as a multiple choice, with "connect another account"; keep asking that until the user says no more, connecting each new one as the `composio` skill says. Each monitored account is its own entry in `sources`, with its `account`, a `label` the user would recognise, and its own scope. Then ask where to look in each account: a Gmail or Outlook label, folder or sender list; Slack or Teams channels and chats; a Notion page or database; a chat group. Save each as an entry in `sources` with a one-line `scope`. A source with no tool in Composio is said so and left out. "None, I upload them myself" is fine: `sources` stays empty and `/ap-bills gather` is not offered. Prove each account with one read of its recent messages or pages; nothing is downloaded or changed.
4. **Accounting workspace.** If the app has organizations, companies or tenants, list them through Composio. If there is one, confirm it; if several, ask which. Save its id and name as `accounting.workspace`. If the app has none, skip.
5. **Bill link (silent, no question).** Read one existing bill through Composio. If the response has its web address, replace the bill's id with `{bill_id}` and the workspace's id with `{workspace_id}` and save it as `accounting.bill_url`. If it has none, leave it out: `/ap-bills post` finds links another way. Never build a link from a guessed pattern, and never ask the user for one here.
6. **Review sheet.** Invoices are reviewed in a spreadsheet, not as a table in chat. Check, without creating anything, what this tool can do, and save the first that works as `review.format`: (1) `sheet`: the host's native spreadsheet artifact (check its artifact types; in Claude, a Sheets artifact); (2) `app`: a spreadsheet app connected through Composio (search `COMPOSIO_SEARCH_TOOLS`, read its connection, connect it if the user wants it); (3) `file`: an `.xlsx` the tool makes and shows; (4) `inline`, the table in chat. Every skill's review tables use this format. Say which one was chosen and why in one line. See `ap-bills`' `references/review-sheet.md`. Ask once that runs may create and update the year's review workbook there, and (when there are sources) the year's gathering workbook (see `ap-bills`' `references/gather-sheet.md`), and nothing else.
7. **Company.** Check each of the three values on its own: `company.name`, `company.gstin` and `company.currency`. A value already saved is shown, not asked. Ask for what is missing in one message (the name, when step 0 did not save it, and the GSTIN or other tax ID). Check a GSTIN has 15 characters; ask again only for that if not. If the user says the company has no tax ID, save `"gstin": ""`, so a later run can tell it was asked. Set `company.currency`, the local currency the books are kept in, as an ISO code: INR for a company with a GSTIN, else read the accounting app's base currency in step 4; ask only if neither tells. Show all three. Write `company` to `ENTITY/settings.json` right away, and do the same after every step that gathers a value, so nothing is lost and no later step asks again. This is the only place the company is asked.
8. **Folder.** This is where gathered invoices land and where extraction reads them from. Ask for the top folder where you keep filed invoices (the path, or the link from Share → Copy link). List it through Composio, following the pitfalls the search returned (for example, a SharePoint path must be rooted at its site). It must open as a folder, not a file.
9. **Learn the layout.** A folder can be laid out any way: month folders, financial-year folders with months inside, vendor folders, or one flat folder. List it and enough sub-folders to see how one month is told apart. Write that in two or three plain sentences with a real example, e.g. "Financial-year folders (`FY 2026-27`), then one folder per month (`08 - Nov`). Invoices sit in vendor sub-folders." If nothing in the names tells the month, ask the user how to tell and write their answer. Write it so a new month can be filed in the right place with the same names: which levels exist, the exact name pattern of each (`08 - Nov`, `FY 2026-27`), and where a financial year starts. Then give a made-up invoice date and the path it would go to (an invoice dated 14 Nov 2026 goes to `<path>`) and have the user confirm or correct it. Save that as `storage.example`. Month folders that are missing are created at gather time, like their siblings.
10. **Confirm and save.** Show the company (shown only, never asked again), the sources and where each is read, the folder, the layout with its example, the organization and the review format. Ask once, when there are sources, that `/ap-bills gather` may upload invoices into month folders in that folder and create missing month folders, never overwrite or delete, and never change a message in a source (`gather.auto_upload` stays false until the schedule step). On yes, write `ENTITY/settings.json`.
11. **Prove a download.** Download one PDF from the folder with the ladder in the `composio` skill ("Downloading files from storage"), and open it. Save the method that worked as `storage.download`. If the default fails and no other method is available, explain why this happens (the default uses a temporary link) and ask the user to either connect SharePoint through the Graph API in Composio, or enable the Microsoft 365 connector (already-enabled is enough). Run the check again when they say it's done. Skip this step only when the folder has no PDFs yet.
12. **Dry run.** Following the layout as step 2 of `ap-bills`' `references/extract.md` does, find the most recent month with files and count its PDFs. Extract nothing.
13. **Report.** First show the checklist again, every line ticked or marked with what is open. Then one table, ✅ or ❌ and what you saw:

   | Check | Proves |
   | --- | --- |
   | Composio | The meta tools answer |
   | Sources | Each monitored account answered a read of recent messages |
   | Storage | Folder listed, layout example confirmed |
   | Download | A PDF downloaded and opened, and by which method |
   | Accounting app | Workspace and vendors readable |
   | Review sheet | Which format will be used |
   | Company | Name, currency and tax ID saved (or the user's answer that it has none) |
   | Gathering | Sources saved, upload permission answered, layout example confirmed |
   | A month's invoices | The dry run found PDFs |

   All ✅: first say "Setup complete: all 13 steps done." and list any the user skipped by their own answer. Then "Ready. Next: `/ap-bills scan` to collect invoices from your sources into the folder for a period you choose, then `/ap-bills extract <YYYY-MM>`, review the sheet, then `/ap-bills post <YYYY-MM>`. For bank and card lines use `/bank-and-recon code`, then `/bank-and-recon reconcile`." Any ❌ or open line: never say setup is complete. Say "Setup incomplete: N of 13 steps done", name each open step and its fix, and run it again when the user says it's done.
14. **Offer a schedule** (optional, not part of the checklist, only when all ✅). Ask: run gathering and extraction weekly, every 2 weeks, monthly, or no. If the tool has a scheduler (in Claude Code: the `schedule` skill), schedule `/ap-bills gather <entity id>` and then `/ap-bills extract <entity id>` for the current month, with this entity's `entity.id` written in both saved commands. A scheduled run finds its company only by that id (`REFS/state.md`), so a company added later never changes what the schedule works on, and a missing one stops it. Repeats are safe because extracted files are skipped. A scheduled run never writes to the accounting app, and it fills the sheets without asking anything. A scheduled gather uploads confident invoices only when the user says yes here ("May scheduled gathers upload the confident invoices to your folder, with the rest waiting for you?"); set `gather.auto_upload` to match their answer. Also ask for an email address to tell when a run finishes (with the workbook link and counts); if given and an email app is connected through Composio, save it as `review.notify`. Then ask who gets the month summary (see `ap-bills`' `references/summary.md`) and from which connected mailbox; save it as `summary`. If the tool has no scheduler, say so.
15. **Offer to save company rules** (optional, only when all ✅). Ask once: "Do you have your own rules or methods to save, for example which invoices are personal, how you pay vendors, or a document that describes how you do a task?" On yes, follow `REFS/profile.md`.

16. **Offer a records store, a context document and lessons** (optional, only when all ✅). Three short questions, each with "no" as a fine answer. Never create anything in the user's apps without the yes below.
    - "Do you use Notion, and do you want a records database and a dashboard in it?" On yes, give the user the prompt in `REFS/notion-records-prompt.md` to paste into Notion AI or an AI of theirs that can create Notion pages, or ask them to name the page where it should live. Never build the structure yourself. When they give the links, read the database once through Composio and check every property of the prompt is there with its type, then save `records` (`store`, `toolkit`, `account`, `database_id`, `context_page_id`, `dashboard_page_id`) and `context.where: "notion"` with the context page. Ask once for a standing yes: runs may add rows to that one database and replace the text of the "Key numbers" callout on the dashboard, and nothing else in Notion. Tell the user the plugin cannot lock the database or set who may edit it, and that the prompt asks for that to be done in Notion. Then copy `settings.json` and the company's rules into the context page, with their yes, as `REFS/records.md` says. The `records`, `context` and `lessons` settings stay only in the local `settings.json`: the page never decides where records go.
    - Without Notion: "Do you want the company context (settings, rules, preferences) kept in one document instead of in this folder, for example a Google Doc or a Word file?" On yes, create it only through the user's document app in Composio, or as a `.docx` they name, with the four headings of `REFS/records.md`, and save `context` (`where: "doc"`, its `toolkit`, `account` and `id` or link). On no, `context.where` stays `local`.
    - "May runs save their own mistakes as short lessons, so the same mistake isn't made twice?" Save the answer as `lessons.record` (true or false). Lessons are in `REFS/lessons.md`.

   Hosted setup does none of this: it has no records store yet.

## Company rules

When the user asks to save, change or show a company rule or method, at any time and without a full setup, follow `REFS/profile.md`.

## Fixes

| Failed | Tell the user |
| --- | --- |
| Composio missing | Connect Composio in the connector settings, then run `/setup` again. |
| An app has no active connection | Open the link from `COMPOSIO_MANAGE_CONNECTIONS`, sign in, say "done". |
| Folder not found, 400, or 403 | Check the link opens the folder itself. A 403 means the connected account has no access: share the folder with it or reconnect with an account that has. |
| Accounting reads fail | The wrong organization or company, or a role without access to bills and vendors. Reconnect with the right account. |
| SharePoint downloads fail or the link expires | Connect SharePoint through the Graph API in Composio, or enable the Microsoft 365 connector. Setup then uses whichever works. |
| A source or account has no tool or won't connect | Leave it out and say so. Other accounts still work. Gathering only reads it, so a read-only connection is enough. |
| No month with PDFs | Show what you listed, ask where one month's invoices are, correct the layout and save again. An empty folder is fine: invoices must be uploaded before a run. |
