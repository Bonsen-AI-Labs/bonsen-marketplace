---
name: setup
description: Set up Bonsen Finance. Checks Composio, connects the user's invoice sources (email, chats, notes), storage and accounting apps through it, and saves the invoice folder, its layout and company details. Use when the user says "set up Bonsen Finance", or when another Bonsen skill says to run /setup.
---

Follow the `composio` skill for every app call. Keep replies short. Ask with your question tool when you have one, else a short numbered list. Never write to the accounting app, storage or any app here, except saving the settings file.

Settings live in `.bonsen/settings.json` in the user's working folder. If you can't write files, show the JSON and ask the user to keep it and paste it at the start of the next chat.

```json
{
  "sources": [{ "toolkit": "<email, chat or notes app>", "account": "<connected account id or alias>", "label": "<the address or workspace, as the user knows it>", "scope": "<label, search, channels or chats>" }],
  "storage": { "toolkit": "<storage app>", "folder": "<path or link>", "layout": "<note>", "example": "<a date and the path it goes to>", "download": "composio | graph | m365" },
  "gather": { "auto_upload": false },
  "accounting": { "toolkit": "<accounting app>", "workspace": { "id": "<id>", "name": "<name>" }, "bill_url": "<link pattern, optional>" },
  "review": { "format": "sheet | app | inline", "where": "<tool or app name>", "notify": "<email, optional>" },
  "summary": { "to": ["<email>"], "from": { "toolkit": "<email app>", "account": "<connected account id or alias>" }, "when": "month_done", "format": "html" },
  "company": { "name": "<name>", "gstin": "<15 characters>", "currency": "<ISO code of the books, e.g. INR>" }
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
- [ ] 7 Company name and GSTIN
- [ ] 8 Invoice folder
- [ ] 9 Folder layout and example confirmed
- [ ] 10 Settings saved
- [ ] 11 PDF download proven
- [ ] 12 Dry run
- [ ] 13 Report

Rules:

- Always walk every step in order, even when `.bonsen/settings.json` already exists. A value already in the settings is not asked again: show it in one line ("Company: Acme Pvt Ltd, 29ABCDE1234F1Z5") and move on unless the user says it's wrong. Only a missing value is asked. A step is skipped only by the user's own answer ("none", "no accounting software", "no PDFs yet"), and that answer is recorded in the settings (`sources: []`, and so on) so a later run can tell it was asked.
- Step 3 is never skipped for lack of an answer: ask it, even if the user only came for extraction.
- Before step 13, read `.bonsen/settings.json` back and check it has `sources` (a list, empty only if the user said none), `storage` with `folder`, `layout` and `example`, `gather`, `review`, and `company`; and `accounting` unless the user has none. Anything missing sends you back to its step.

## Steps

1. **Composio.** Check the meta tools as the `composio` skill says. If missing, stop with its message.
2. **Ask which apps.** Never assume. Ask two questions, with these examples and "another". First: "Which app do you keep your invoices in, once filed?" (SharePoint, OneDrive, Google Drive, Dropbox, Box). Keep it that short: where they arrive is asked next. Second: "Which accounting software do you use?" (Zoho Books, QuickBooks, Xero, Tally). Search `COMPOSIO_SEARCH_TOOLS` for each answer and read its connection status. Connect any that are not active, as the `composio` skill says, and save the toolkit names Composio returns. If the user has no accounting software yet, extraction still works: skip the accounting steps and say `/push-to-crm` needs one.
3. **Invoice sources.** Invoices reach people in many places. Ask, as a multiple choice and with "another": "Where do vendor invoices reach you?" (Gmail, Outlook, Slack, Microsoft Teams, Notion, WhatsApp or Telegram group chats, Google Drive or a shared inbox folder, another). For each answer search `COMPOSIO_SEARCH_TOOLS` and list the accounts Composio has connected for it (several is normal: a personal and a shared mailbox, two workspaces). Show them by address or workspace name and ask which to monitor, as a multiple choice, with "connect another account"; keep asking that until the user says no more, connecting each new one as the `composio` skill says. Each monitored account is its own entry in `sources`, with its `account`, a `label` the user would recognise, and its own scope. Then ask where to look in each account: a Gmail or Outlook label, folder or sender list; Slack or Teams channels and chats; a Notion page or database; a chat group. Save each as an entry in `sources` with a one-line `scope`. A source with no tool in Composio is said so and left out. "None, I upload them myself" is fine: `sources` stays empty and `/gather-invoices` is not offered. Prove each account with one read of its recent messages or pages; nothing is downloaded or changed.
4. **Accounting workspace.** If the app has organizations, companies or tenants, list them through Composio. If there is one, confirm it; if several, ask which. Save its id and name as `accounting.workspace`. If the app has none, skip.
5. **Bill link (silent, no question).** Read one existing bill through Composio. If the response has its web address, replace the bill's id with `{bill_id}` and the workspace's id with `{workspace_id}` and save it as `accounting.bill_url`. If it has none, leave it out: `/push-to-crm` finds links another way. Never build a link from a guessed pattern, and never ask the user for one here.
6. **Review sheet.** Invoices are reviewed in a spreadsheet, not as a table in chat. Check, without creating anything, what this tool can do, and save the first that works as `review.format`: (1) `sheet`: a spreadsheet the tool makes and shows itself (in Claude, a Claude sheet; in ChatGPT or any tool that makes and shows `.xlsx` files, an `.xlsx`); (2) `app`: a spreadsheet app connected through Composio (search `COMPOSIO_SEARCH_TOOLS`, read its connection, connect it if the user wants it); (3) `inline`, the table in chat. Say which one was chosen and why in one line. See `invoice-sop`'s `references/review-sheet.md`. Ask once that runs may create and update the year's review workbook there, and (when there are sources) the year's gathering workbook (see `gather-invoices`' `references/gather-sheet.md`), and nothing else.
7. **Company.** Skip the question if `company` is already in the settings (just show it). Otherwise ask once for the company's name and GSTIN together, in one message. Check the GSTIN has 15 characters; ask again only for that if not. Set `company.currency`, the local currency the books are kept in, as an ISO code: INR for a company with a GSTIN, else read the accounting app's base currency in step 4; ask only if neither tells. Show it with the company. Write `company` to `.bonsen/settings.json` right away, and do the same after every step that gathers a value, so nothing is lost and no later step asks again. This is the only place the company is asked.
8. **Folder.** This is where gathered invoices land and where extraction reads them from. Ask for the top folder where you keep filed invoices (the path, or the link from Share → Copy link). List it through Composio, following the pitfalls the search returned (for example, a SharePoint path must be rooted at its site). It must open as a folder, not a file.
9. **Learn the layout.** A folder can be laid out any way: month folders, financial-year folders with months inside, vendor folders, or one flat folder. List it and enough sub-folders to see how one month is told apart. Write that in two or three plain sentences with a real example, e.g. "Financial-year folders (`FY 2026-27`), then one folder per month (`08 - Nov`). Invoices sit in vendor sub-folders." If nothing in the names tells the month, ask the user how to tell and write their answer. Write it so a new month can be filed in the right place with the same names: which levels exist, the exact name pattern of each (`08 - Nov`, `FY 2026-27`), and where a financial year starts. Then give a made-up invoice date and the path it would go to (an invoice dated 14 Nov 2026 goes to `<path>`) and have the user confirm or correct it. Save that as `storage.example`. Month folders that are missing are created at gather time, like their siblings.
10. **Confirm and save.** Show the company (shown only, never asked again), the sources and where each is read, the folder, the layout with its example, the organization and the review format. Ask once, when there are sources, that `/gather-invoices` may upload invoices into month folders in that folder and create missing month folders, never overwrite or delete, and never change a message in a source (`gather.auto_upload` stays false until the schedule step). On yes, write `.bonsen/settings.json`.
11. **Prove a download.** Download one PDF from the folder with the ladder in the `composio` skill ("Downloading files from storage"), and open it. Save the method that worked as `storage.download`. If the default fails and no other method is available, explain why this happens (the default uses a temporary link) and ask the user to either connect SharePoint through the Graph API in Composio, or enable the Microsoft 365 connector (already-enabled is enough). Run the check again when they say it's done. Skip this step only when the folder has no PDFs yet.
12. **Dry run.** Following the layout as `invoice-sop` step 2 does, find the most recent month with files and count its PDFs. Extract nothing.
13. **Report.** First show the checklist again, every line ticked or marked with what is open. Then one table, ✅ or ❌ and what you saw:

   | Check | Proves |
   | --- | --- |
   | Composio | The meta tools answer |
   | Sources | Each monitored account answered a read of recent messages |
   | Storage | Folder listed, layout example confirmed |
   | Download | A PDF downloaded and opened, and by which method |
   | Accounting app | Workspace and vendors readable |
   | Review sheet | Which format will be used |
   | Company | GSTIN saved |
   | Gathering | Sources saved, upload permission answered, layout example confirmed |
   | A month's invoices | The dry run found PDFs |

   All ✅: first say "Setup complete: all 13 steps done." and list any the user skipped by their own answer. Then "Ready. Next: `/scan-invoices` to collect invoices from your sources into the folder for a period you choose, then `/run-invoice-extraction <YYYY-MM>`, review the sheet, then `/push-to-crm <YYYY-MM>`. For bank and card lines use `/gl-coding`." Any ❌ or open line: never say setup is complete. Say "Setup incomplete: N of 13 steps done", name each open step and its fix, and run it again when the user says it's done.
14. **Offer a schedule** (optional, not part of the checklist, only when all ✅). Ask: run gathering and extraction weekly, every 2 weeks, monthly, or no. If the tool has a scheduler (in Claude Code: the `schedule` skill), schedule `/gather-invoices` and then `/run-invoice-extraction` for the current month; repeats are safe because extracted files are skipped. A scheduled run never writes to the accounting app, and it fills the sheets without asking anything. A scheduled gather uploads confident invoices only when the user says yes here ("May scheduled gathers upload the confident invoices to your folder, with the rest waiting for you?"); set `gather.auto_upload` to match their answer. Also ask for an email address to tell when a run finishes (with the workbook link and counts); if given and an email app is connected through Composio, save it as `review.notify`. Then ask: "When a month is done, email a summary of its invoices (storage link, matched or not, and the suspense list) to that address? Send it from which connected mailbox?" On yes, save `summary` (`to`, `from` with that mailbox's toolkit and account, `when: "month_done"`, `format: "html"`); see the `month-summary` skill. If the tool has no scheduler, say so, and still offer the month summary: it is also sent at the end of `/push-to-crm`.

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
