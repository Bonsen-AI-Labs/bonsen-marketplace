---
name: setup
description: Set up Bonsen invoice extraction one step at a time, with or without a Bonsen account, with short prompts and clickable action links. Use when the user asks to set up Bonsen, or when another Bonsen skill says to run /setup.
---

Set up invoice extraction using the checklist below. Complete one item before asking about the next.

## Mode: with or without a Bonsen account

Call `invoice` `get_settings` quietly first. If it answers, use **connected setup** (everything below). If the connector is missing or asks to sign in, ask one question: "Do you have a Bonsen account? With one, Bonsen reads your SharePoint folder and your team reviews together. Without one, I read invoices here and you review them in your browser; nothing is stored by Bonsen." Offer **I have an account** or **Continue without one**.

### Local setup (no account)

Show this checklist instead, one item at a time:

> - [ ] Company country and tax id (optional)
> - [ ] Where your invoices are
> - [ ] Accounting connector (optional)

1. **Company.** "Your company's country and tax id (GSTIN, VAT number, ABN…) let the review page check that invoices are billed to you. What are they? You can skip this." Keep the answers in this conversation; there is nothing to save.
2. **Invoices.** Ask where a month's invoices are: attached here, a folder on this computer, or the user's own Microsoft 365 or Google Drive connector. Open it once and count the PDFs of the most recent month to prove it works.
3. **Accounting (optional).** If a Zoho Books, Xero or QuickBooks connector answers a read, say vendor matching and duplicate checks will use it (read-only). Otherwise say they're skipped; nothing else changes.

Finish: "Ready. Run `/run-invoice-extraction <YYYY-MM>`; you'll review in your browser at [platform.bonsen.ai/invoice/local](https://platform.bonsen.ai/invoice/local) and export to Zoho Books, Xero, QuickBooks, CSV or Excel." Up to 50 invoices per run; larger runs need a Bonsen account. Skip the rest of this file.

## Connected setup

## Conversation style

- At the beginning, show the short checklist, then start the first incomplete item in the same reply. Keep its progress in this conversation: pending, current, complete, blocked, or skipped (optional items only). Mark an item complete only after its check or save succeeds; a user saying "done" triggers verification. Do not show a status table or pass/fail grid.
- Each prompt has a short step label, one sentence explaining what the item is and why it is needed, and **one question or action**. Usually two or three short sentences are enough. Do not bundle questions, including in a question tool. Wait for the user's answer or action result before continuing.
- Use a question tool when available, with concise choices for the current question only; otherwise ask directly in chat. Put clickable links in the chat even when using a question tool.
- Make every URL the user needs to visit a descriptive Markdown hyperlink, with the main action on its own line in bold: **[Connect Microsoft 365](<URL returned by the tool>)**. Use the actual URL returned by a tool, already supplied by the user, or documented below. Never show a bare URL, a URL in a code block, or an invented settings link. If the host has no known settings URL, give its short menu path instead.
- Check existing settings quietly and skip completed work. Show progress with only the item just completed and the next item, e.g. "✓ Microsoft 365 connected. Next: Zoho Books." Do not repeat the full checklist unless the user asks for progress. Keep tool names, raw responses and diagnostic detail out of normal prompts.
- If a check fails, explain only that issue and give one next action. Recheck after the user acts. Do not continue to unrelated checks or collect a list of failures. If an admin is needed, say who must act and pause there; resume at the blocked step when resolved.
- Keep confirmed choices during this conversation. When resuming, recheck the blocked item and any dependent state that may have changed; do not restart the questionnaire.

## Opening checklist

> We'll work through this checklist, one item at a time:
>
> - [ ] Bonsen account
> - [ ] Microsoft 365 connection
> - [ ] Zoho Books connection
> - [ ] Invoice storage connection
> - [ ] Company country and tax id
> - [ ] Zoho Books link (optional)
> - [ ] Invoice folder and layout
> - [ ] Folder access and invoice check
>
> I'll check what's already connected and guide you through anything missing.

Follow this with the first needed action, or keep checking quietly if no user input is needed yet. Ask only about the current checklist item. Offer scheduling as an optional follow-on checklist after the required setup works; track its frequency and notification separately, and mark it skipped if declined or unavailable.

## Invoice extraction

During invoice extraction setup, never write to Zoho Books or SharePoint. Check the Zoho connection by reading vendors only. Do not start extraction. Saving Bonsen settings, connecting storage and confirming the company-wide folder are part of setup.

The `invoice` connector comes with this plugin and uses an invite-only Bonsen account. It may appear under another name (such as "Invoice extraction"); identify it by its tools (`get_settings`, `start_run`, `check_setup`). Microsoft 365 and Zoho Books come from the AI tool's connector list.

Run these steps in order. Resolve each failed check before moving to the next step. Use the relevant recovery below when needed.

### 1. Bonsen account

Call `invoice` `get_settings`. Keep its settings for the following steps.

If the connector is missing or needs sign-in, explain: "Bonsen connects this chat to your company's invoice workflow." Give the host's connector action or settings path, then wait and retry `get_settings`. For a Bonsen sign-in page, use **[Sign in to Bonsen](https://platform.bonsen.ai)**. If sign-in is refused because there is no account, explain that accounts are invite only and ask the user to get an invite from their company's Bonsen admin. Do not ask for passwords or tokens.

### 2. Microsoft 365, then Zoho Books

These are two separate checks and, when needed, separate prompts:

1. Microsoft 365: call `get_me`. If unavailable, explain: "Microsoft 365 lets this chat find and read your SharePoint invoice folder." Ask the user to connect **Microsoft 365** from the host's connector list and sign in with an account that can open the invoice folder. Wait and retry.
2. Zoho Books: call `ZohoBooks_list_vendors` (one page). If unavailable, explain: "Zoho Books lets Bonsen match invoices to your company's vendors. Setup only reads data." Ask the user to connect **Zoho Books** and select the company's organisation. Wait and retry.

For hosts without a known settings URL, use the menu path (in Claude: Settings → Connectors → Browse connectors). Do not send the user to several connector settings at once.

### 3. Invoice storage

`get_settings` returns `storage` (`connected`, `provider`, `account`, `available_providers`). This is Bonsen's access to the folder, separate from the chat's Microsoft 365 connector.

- If `storage.connected` is true, briefly say which `storage.account` is connected and keep it. Reconnect only if the user requests another account or a tool reports that the connection has lapsed.
- If disconnected and `available_providers` is empty, explain that Bonsen has not enabled storage connections on this server. Ask the user to contact Bonsen and pause.
- Otherwise call `connect_storage` with `provider` `microsoft`. Explain: "This lets Bonsen read invoices from SharePoint using your Microsoft account." Put the returned URL on its own line as **[Connect invoice storage](<returned URL>)**. Give only the immediate sign-in instruction from its `steps`, the `expires_in_minutes` expiry, and ask the user to reply "done" when the page says Microsoft 365 is connected. They must use an account that can open the invoice folder; mention signing in to Bonsen first only if the returned steps require it or the user encounters it.
- After "done", call `get_settings` again. Continue only when `storage.connected` is true; confirm the account in one line. If the link expired, generate a new one for this same step.
- Only a Bonsen organisation owner or admin can connect storage. If the tool denies permission, ask the user to have an owner or admin run `/setup` and pause.

### 4. Company details

Check each setting separately; only an owner or admin can save these.

1. If `country` is empty, ask for the company's country and save its two-letter code with `set_settings` `country`. If already set, do not ask again.
2. If `our_tax_id` is empty, ask: "Your company's tax id (GSTIN, VAT number, ABN…) identifies it as the buyer on invoices. What is it?" Work out its type from the format and the country (`in_gstin`, `gb_vat`, `eu_vat`, `au_abn`, …; see the list in the invoice-sop extractor reference) and call `set_settings` with `our_tax_id` and `our_tax_id_type`. If refused, explain the returned validation issue briefly and ask for the corrected id. If already set, do not ask again.
3. If `zoho_books_url` is missing, ask once: "Your Zoho Books organisation link lets the review page open each bill. Would you like to add it?" Offer **Add link** or **Skip**. If adding, ask for the organisation's link in a separate prompt, then save it with `set_settings` using `zoho_books_url`. Do not invent a link or render an example with a fake organisation ID as a destination. If skipped or already set, continue.

If a required setting needs an admin, explain and pause. If the optional Zoho link cannot be saved because of permissions, explain and continue without it.

### 5. Invoice folder

1. If `sharepoint_folder` is configured, show `sharepoint_folder_name` as a clickable link to the folder when an HTTPS link is available. Ask: "This is where Bonsen looks for invoices. Keep this folder for everyone at your company?" Offer **Keep** or **Change**. Do not render an internal `file:///` URI as a browser link.
   - **Keep:** if `sharepoint_folder_layout` is set, proceed to verification. Otherwise learn its layout below.
   - **Change**, or no folder configured: ask for the SharePoint folder link: "Bonsen needs the folder containing your invoices. Open it in SharePoint, choose Share → Copy link, and paste the link here." Do not also ask about its layout yet.
2. **Learn the layout.** For a new link, resolve its `file:///` URI with `sharepoint_folder_search`. Use Microsoft 365 `read_resource` to list the folder and enough sub-folders to see how one month's invoices are identified. Layouts may use months, years or financial years, vendors, or one flat folder. If the folder cannot be resolved, or names do not identify months, ask one focused question about how to find a month's invoices. Record the answer as the layout.
3. **Confirm, then save.** Describe the layout in one or two short sentences with a real example from the listing, e.g. "Year folders, then month folders such as ‘Nov 2026’. Invoices sit inside vendor folders." Show the folder as a clickable link when available. Ask: "Use this folder and layout for invoice extraction for everyone at your company?" Only on yes, call `set_sharepoint_folder` with the link (or URI) and layout. If declined, ask what to change before saving.
4. **Verify in sequence.** Resolve any failure before the next check:
   - Call `invoice` `check_setup` to prove Bonsen can read the folder through its connected storage account.
   - List `sharepoint_folder` with Microsoft 365 `read_resource` to prove the user's chat can read it.
   - Following the layout as `invoice-sop` step 3 does, find the most recent month with files and count its PDFs. Start no run. If none are found, use the recovery below; do not claim a successful invoice check.

### Finish and optional schedule

When the required checks pass, reply briefly: "Invoice extraction is ready. Found N PDFs for <month>. Next: `/run-invoice-extraction <YYYY-MM>`." Add **[Open invoice review](https://platform.bonsen.ai/invoice)** on its own line. Do not repeat completed checks in a table. If the folder is confirmed empty, say "The folder is connected. Upload invoices before running extraction" instead of claiming invoices were found.

Only after all required checks pass and a month with PDFs is found, offer scheduling one question at a time; let the user decline:

1. "Run extraction automatically so invoices are ready to review?" Offer **Weekly**, **Every 2 weeks**, **Monthly**, or **No**.
2. If scheduling: "How should I tell you when it's done?" Offer only what the host supports: a push notification, an email to yourself (Gmail or Outlook connector), or none.

Use the host's own scheduler (in Claude Code: the `schedule` skill). The task runs `/run-invoice-extraction` for the current month; already-extracted files are skipped. It sends only the chosen notification: "N invoices ready to review", with [Open invoice review](https://platform.bonsen.ai/invoice) as a hyperlink wherever the notification format supports it. It never runs `/push-to-zoho`. If no scheduler is available, say so briefly and finish without asking scheduling questions. Confirm a created schedule and notification in one line; do not claim it is scheduled without a successful scheduler result.

## Recovery for the current step

Apply only the relevant recovery, keeping the same short, single-action format. These are instructions for the assistant, not a list to show the user.

- **Connector missing or sign-in required:** use the corresponding connection step above. The `invoice` connector uses Bonsen; Microsoft 365 and Zoho Books are added from the host's connector list.
- **"Not enabled" (403), or signed in but nothing allowed:** ask the company's Bonsen admin to contact Bonsen to enable invoice extraction or correct the organisation settings.
- **Account suspended/deleted or not an active member:** ask the user to sign in again and select their company's organisation. If it persists, ask them to contact their Bonsen admin.
- **"Pick an organisation when you sign in":** ask the user to reconnect the `invoice` connector and select their company's organisation.
- **Monthly quota exhausted:** ask the Bonsen admin to contact Bonsen to raise the documents-per-month quota.
- **"Missing or invalid settings":** name only the settings that need fixing. Guide an owner or admin through the relevant company detail one at a time using `set_settings`, or link to **[Open invoice settings](https://platform.bonsen.ai/services/invoice)**.
- **Folder cannot be read by Bonsen:** first ask the user to open the folder link and confirm it opens a folder, not a file or search page. If the tool reports disconnected or expired storage, return to the storage step; fallback: **[Open invoice settings](https://platform.bonsen.ai/services/invoice)**, then **Connect Microsoft 365**. If storage is connected but access is denied, ask for access from the folder owner or reconnect with an account that has access, one action at a time. If an admin must help, give the clickable folder link and relevant error to pass on.
- **Link points to a file:** ask for the containing folder's link.
- **User cannot list the folder but Bonsen can:** ask the folder owner to share it with the user's Microsoft account.
- **Zoho reads fail after sign-in:** ask the user to select the company's Zoho Books organisation. If access still fails, ask their admin for access to vendors and bills.
- **No month with PDFs:** briefly describe what was found and ask where one month's invoices are. Correct the layout and confirm before saving again. A confirmed empty folder is allowed; explain that invoices must be uploaded before a run, without repeatedly asking for files.
