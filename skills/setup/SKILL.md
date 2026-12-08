---
name: setup
description: Set up Bonsen Finance. Checks Composio, connects the user's storage and accounting apps through it, and saves the invoice folder and company details. Use when the user says "set up Bonsen Finance", or when another Bonsen skill says to run /setup.
---

Follow the `composio` skill for every app call. Keep replies short. Ask with your question tool when you have one, else a short numbered list. Never write to the accounting app, storage or any app here, except saving the settings file.

Settings live in `.bonsen/settings.json` in the user's working folder. If you can't write files, show the JSON and ask the user to keep it and paste it at the start of the next chat.

```json
{
  "storage": { "toolkit": "<storage app>", "folder": "<path or link>", "layout": "<note>", "download": "composio | graph | m365" },
  "accounting": { "toolkit": "<accounting app>", "workspace": { "id": "<id>", "name": "<name>" }, "bill_url": "<link pattern, optional>" },
  "review": { "format": "sheet | app | inline", "where": "<tool or app name>", "notify": "<email, optional>" },
  "company": { "name": "<name>", "gstin": "<15 characters>" }
}
```

## Steps

1. **Composio.** Check the meta tools as the `composio` skill says. If missing, stop with its message.
2. **Ask which apps.** Never assume. Ask two questions, with these examples and "another": "Where are your invoice files?" (SharePoint, OneDrive, Google Drive, Dropbox, Box) and "Which accounting software do you use?" (Zoho Books, QuickBooks, Xero, Tally). Search `COMPOSIO_SEARCH_TOOLS` for each answer and read its connection status. Connect any that are not active, as the `composio` skill says, and save the toolkit names Composio returns. If the user has no accounting software yet, extraction still works: skip the accounting steps and say `/push-to-crm` needs one.
3. **Accounting workspace.** If the app has organizations, companies or tenants, list them through Composio. If there is one, confirm it; if several, ask which. Save its id and name as `accounting.workspace`. If the app has none, skip.
4. **Bill link (silent, no question).** Read one existing bill through Composio. If the response has its web address, replace the bill's id with `{bill_id}` and the workspace's id with `{workspace_id}` and save it as `accounting.bill_url`. If it has none, leave it out: `/push-to-crm` finds links another way. Never build a link from a guessed pattern, and never ask the user for one here.
5. **Review sheet.** Invoices are reviewed in a spreadsheet, not as a table in chat. Check, without creating anything, what this tool can do, and save the first that works as `review.format`: (1) `sheet`: a spreadsheet the tool makes and shows itself (in Claude, a Claude sheet; in ChatGPT or any tool that makes and shows `.xlsx` files, an `.xlsx`); (2) `app`: a spreadsheet app connected through Composio (search `COMPOSIO_SEARCH_TOOLS`, read its connection, connect it if the user wants it); (3) `inline`, the table in chat. Say which one was chosen and why in one line. See `invoice-sop`'s `references/review-sheet.md`. Ask once that runs may create and update the year's review workbook there, and nothing else.
6. **Company.** Ask for the company's GSTIN (15 characters) and name. Check the GSTIN has 15 characters; ask again if not.
7. **Folder.** Ask for the invoice folder (the path, or the link from Share → Copy link). List it through Composio, following the pitfalls the search returned (for example, a SharePoint path must be rooted at its site). It must open as a folder, not a file.
8. **Learn the layout.** A folder can be laid out any way: month folders, financial-year folders with months inside, vendor folders, or one flat folder. List it and enough sub-folders to see how one month is told apart. Write that in two or three plain sentences with a real example, e.g. "Financial-year folders (`FY 2026-27`), then one folder per month (`08 - Nov`). Invoices sit in vendor sub-folders." If nothing in the names tells the month, ask the user how to tell and write their answer.
9. **Confirm and save.** Show the folder, the layout, the organization and the review format. On yes, write `.bonsen/settings.json`.
10. **Prove a download.** Download one PDF from the folder with the ladder in the `composio` skill ("Downloading files from storage"), and open it. Save the method that worked as `storage.download`. If the default fails and no other method is available, explain why this happens (the default uses a temporary link) and ask the user to either connect SharePoint through the Graph API in Composio, or enable the Microsoft 365 connector (already-enabled is enough). Run the check again when they say it's done. Skip this step only when the folder has no PDFs yet.
11. **Dry run.** Following the layout as `invoice-sop` step 2 does, find the most recent month with files and count its PDFs. Extract nothing.
12. **Report.** One table, ✅ or ❌ and what you saw:

   | Check | Proves |
   | --- | --- |
   | Composio | The meta tools answer |
   | Storage | Folder listed |
   | Download | A PDF downloaded and opened, and by which method |
   | Accounting app | Workspace and vendors readable |
   | Review sheet | Which format will be used |
   | Company | GSTIN saved |
   | A month's invoices | The dry run found PDFs |

   All ✅: "Ready. Next: `/run-invoice-extraction <YYYY-MM>`, review the sheet, then `/push-to-crm <YYYY-MM>`. For bank and card lines use `/gl-coding`." Any ❌: say the fix and run that check again when the user says it's done.
13. **Offer a schedule** (only when all ✅). Ask: run extraction weekly, every 2 weeks, monthly, or no. If the tool has a scheduler (in Claude Code: the `schedule` skill), schedule `/run-invoice-extraction` for the current month; repeats are safe because extracted files are skipped. A scheduled run never pushes to the accounting app, and it fills the review sheet without asking anything. Also ask for an email address to tell when a run finishes (with the workbook link and counts); if given and an email app is connected through Composio, save it as `review.notify`. If the tool has no scheduler, say so.

## Fixes

| Failed | Tell the user |
| --- | --- |
| Composio missing | Connect Composio in the connector settings, then run `/setup` again. |
| An app has no active connection | Open the link from `COMPOSIO_MANAGE_CONNECTIONS`, sign in, say "done". |
| Folder not found, 400, or 403 | Check the link opens the folder itself. A 403 means the connected account has no access: share the folder with it or reconnect with an account that has. |
| Accounting reads fail | The wrong organization or company, or a role without access to bills and vendors. Reconnect with the right account. |
| SharePoint downloads fail or the link expires | Connect SharePoint through the Graph API in Composio, or enable the Microsoft 365 connector. Setup then uses whichever works. |
| No month with PDFs | Show what you listed, ask where one month's invoices are, correct the layout and save again. An empty folder is fine: invoices must be uploaded before a run. |
