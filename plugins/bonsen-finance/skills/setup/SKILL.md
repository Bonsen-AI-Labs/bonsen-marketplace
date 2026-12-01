---
name: setup
description: Set up the Bonsen finance workflows you choose. Today that is invoice extraction, with its connectors and the SharePoint invoice folder. Use when the user asks to set up Bonsen, or when another Bonsen skill says to run /setup.
---

Set up the finance workflows the user picks. Keep replies short. Ask with your question tool when you have one, else with a short numbered list.

1. **Ask which workflows to set up** (multi-select), even while there is only one:

   | Workflow | What it does |
   | --- | --- |
   | Invoice extraction | Reads a month's vendor invoices from SharePoint for review, then pushes them to Zoho Books |

2. Run the section below for each one picked, in the table's order. A section that stops with a fix doesn't stop the others.
3. Reply with one line per workflow: ready, or what to fix.

## Invoice extraction

Requires a Bonsen account (invite only, sign in at platform.bonsen.ai), the `invoice` connector (comes with this plugin), your company's Microsoft 365 connected to Bonsen (a one-time step for an owner or admin: platform.bonsen.ai/services/invoice → **Connect Microsoft 365**), and the **Zoho Books** and **Microsoft 365** connectors from your AI tool's connector list (in Claude: Settings → Connectors → Browse connectors).

The `invoice` connector may appear under another name in the user's AI tool (for example "Invoice extraction", or a name they chose). Find it by its tools (`get_settings`, `start_run`, `check_setup`), not by its name.

Run every check, even after one fails, so the user sees everything at once. Never write to Zoho or SharePoint here.

1. **Connections.** Try each and note pass or fail:
   - `invoice`: `get_settings`.
   - Microsoft 365: `get_me`.
   - Zoho Books: `ZohoBooks_list_vendors` (one page).
2. **Folder.** If `invoice` answered: say which folder is set (`sharepoint_folder_name`) and ask: keep it, or use another. The choice applies to everyone at the company.
   - **Another:** ask for the folder's SharePoint link (Share → Copy link, or the browser's address). Go to step 3 with that link.
   - **Keep:** if `sharepoint_folder_layout` is set, go to step 5. Otherwise go to step 3 with `sharepoint_folder`.
3. **Learn the layout.** A folder can be laid out any way: month folders, year or financial-year folders with months inside, vendor folders, or every file in one place. With Microsoft 365 `read_resource`, list the folder and enough sub-folders to see how one month's invoices are told apart. For a new link, first find the folder's `file:///` URI with `sharepoint_folder_search` (if you can't, skip the listing and ask the user how the folder is laid out). Write the layout in two or three plain sentences with a real example, e.g. "Financial-year folders (`FY 2026-27`), then one folder per month (`08 - Nov`). Invoices sit in vendor sub-folders." If nothing in the names tells the month (one flat folder), ask the user how to tell, and write their answer.
4. **Confirm, then save.** Show the folder name and the layout and ask: "Use `<name>` for invoice extraction, for everyone?" On yes, call `invoice` `set_sharepoint_folder` with the link (or URI) and the layout.
5. **Prove the folder works.**
   - Backend: `invoice` `check_setup` (the backend reads the folder through its own Microsoft Graph access, separate from the user's).
   - User: list `sharepoint_folder` with Microsoft 365 `read_resource`.
   - Dry run: following the layout as `invoice-sop` step 3 does, find the most recent month that has files and count its PDFs. Start no run.
6. **Report.** One table, a row per check, with ✅ or ❌ and what you saw (folder name, month found and PDF count, vendor count, GSTIN):

   | Check | Proves |
   | --- | --- |
   | Invoice backend | `get_settings` answered |
   | Microsoft 365 | `get_me` answered |
   | Zoho Books | Vendors can be read |
   | Folder, backend | `check_setup` passed |
   | Folder, you | You can list the folder |
   | A month's invoices | The dry run found a month with PDFs |

   All ✅: "Invoice extraction ready. Next: `/run-invoice-extraction <YYYY-MM>`, review at https://platform.bonsen.ai/invoice, then `/push-to-zoho <YYYY-MM>`."
   Any ❌: walk the user through its fix below, one at a time, and run that check again when they say it's done. Say plainly which fixes need their Bonsen admin.
7. **Offer a schedule** (only when everything is ✅; skip otherwise). Ask, one question each, and let them say no:
   - "Run invoice extraction automatically, so invoices are ready to review?" **Weekly**, **every 2 weeks**, **monthly**, or **no**.
   - If not no: "Tell you when it's done?" Offer only what this AI tool has: a **push notification**, an **email to yourself** (Gmail or Outlook connector), or **none**.

   On a schedule, use the AI tool's own scheduler (in Claude Code: the `schedule` skill). The scheduled task runs `/run-invoice-extraction` for the current month (already-extracted files are skipped, so repeats are safe) and, when it finishes, sends the chosen notification: "N invoices ready to review at https://platform.bonsen.ai/invoice". It never runs `/push-to-zoho`. If the tool has no scheduler, say so and move on. Add one line to the reply: the schedule and the notification, or "no schedule".

### Fixes

| Failed | What to tell the user |
| --- | --- |
| A connector isn't there or asks to sign in | "Open your AI tool's connector settings (in Claude: Settings → Connectors), connect `<name>` and sign in." `invoice` comes with this plugin and signs in with your Bonsen account. `Zoho Books` and `Microsoft 365` are added from the connector list. If `invoice` refuses the sign-in, you have no Bonsen account yet: accounts are invite only, so ask your company's Bonsen admin for an invite. |
| The tools answer "not enabled" (403), or the sign-in worked but nothing is allowed | Your org does not have invoice extraction turned on, or its settings are invalid. Ask your company's Bonsen admin to contact Bonsen to enable it for the org. |
| "This account is suspended or deleted", or "not an active member of that organisation" | The Bonsen account or org was suspended, or you picked an org you do not belong to. Sign in again and pick your company's org; if it persists, ask your Bonsen admin. |
| "Pick an organisation when you sign in" | Disconnect and reconnect the `invoice` connector, and choose your company's org on the sign-in page. |
| A tool says the monthly quota is used up | The org reached its documents-per-month quota. Ask your company's Bonsen admin to contact Bonsen to raise it. |
| `get_settings` errors with "Missing or invalid settings" | Admin: the named settings are wrong. Your Bonsen admin fixes them at platform.bonsen.ai/services/invoice. Give the user the names to pass on. |
| `set_sharepoint_folder` or `check_setup` can't read the folder | First check the link: it must open the folder itself in a browser, not a file or a search page. If the link is right and the message says to connect your storage, nobody has connected Microsoft 365 to Bonsen yet: an owner or admin of your Bonsen org opens platform.bonsen.ai/services/invoice, clicks **Connect Microsoft 365** and signs in with a Microsoft account that can open the folder. If it says to reconnect Microsoft 365, the connection has expired or was revoked: do the same again. If it is connected and still can't read the folder, that Microsoft account has no access to the site: reconnect with one that does, or ask the folder's owner to share it. Give the user the folder link and the error text to pass on. |
| The link points at a file | Ask for the link of the folder that holds it. |
| The user can't list the folder, the backend can | The user's own account has no access. Ask the folder's owner to share it with them. |
| Zoho reads fail after sign-in | The wrong Zoho organisation or a role without Bills access. Ask the admin for the company's Zoho Books organisation with access to vendors and bills. |
| No month with PDFs | Show what you listed. Ask where one month's invoices are, correct the layout, and save it again (step 4). An empty folder is fine: say invoices must be uploaded before a run. |
